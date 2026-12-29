"""Local copy-only design pipeline. Input text never becomes executable JS."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from . import lceda, pcb_view
from .project_review import _read_ioc, _pin_field
from .eda_source import DEMO, NET, ROOT, R1, complete_text_style, generate, unpack_archive
from .reconcile import parse_protel_netlist
from .routing_policy import penalty
from .routing import Router, layout, verify_geometry
from .route_rules import load_rules
from .copper import audit
from .signoff import screen, plane_contacts, enforce_reference

JS = Path(__file__).with_name("eda")
LOCK = threading.Lock()
DEFAULT_OUT = ROOT / "design-runs"


def digest(file):
    with file.open("rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
        return h.hexdigest()


def store(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")


def _files(source):
    if source.suffix.lower() != ".eprj3":
        if source.suffix.lower()==".eprj2" and any(Path(str(source)+s).exists() for s in ("-wal","-journal")):
            raise ValueError("请先在嘉立创中保存并关闭源工程，或另存为 .eprj3")
        return [source]
    if len(list(source.parent.glob("*.eprj3"))) != 1:
        raise ValueError("请把单个 .eprj3 工程放在独立目录")
    files = [source]
    # Only the EPRJ3 design tree; never follow junctions or copy sibling projects.
    for name in ("pcb","sch","panel"):
        root = source.parent / name
        if not root.exists():
            continue
        for base,dirs,names in os.walk(root):
            for p in [Path(base)] + [Path(base)/f for f in dirs+names]:
                if p.is_symlink() or getattr(p.lstat(),"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise ValueError("副本模式不接受符号链接或目录联接")
            files.extend(Path(base)/f for f in names)
    if not any(p.suffix.lower()==".esch2" for p in files):
        raise ValueError("找不到 sch 下的 .esch2 图页")
    return files


@contextmanager
def session(project):
    result = lceda.run(["open","--path",project.as_posix(),"--headless","true"],timeout=90)
    sid = result.get("sessionId")
    if not sid:
        raise lceda.LcedaError("嘉立创未返回会话 ID")
    try:
        def invoke(action, options):
            script = "const cfg=JSON.parse(" + json.dumps(json.dumps(options,allow_nan=False)) + ");\n"
            script += (JS/"common.js").read_text(encoding="utf8")+"\n"
            script += (JS/(action+".js")).read_text(encoding="utf8")
            with tempfile.TemporaryDirectory(prefix="chip-design-") as tmp:
                js = Path(tmp)/"job.js"
                js.write_text(script,encoding="utf8")
                # Retry only the readiness guard, never replay edits after a timeout.
                for attempt in range(8):
                    try:
                        r = lceda.run(["invoke","--session",sid,"--code-file",js.as_posix(),
                                      "--timeout","120000"],timeout=135)
                        if not isinstance(r,dict):
                            raise lceda.LcedaError("CLI 返回数据格式无效")
                        return r
                    except lceda.LcedaError as exc:
                        if "等待工程树" not in str(exc) or attempt==7:
                            raise
                        time.sleep(1.3)
        yield invoke
    finally:
        lceda.close_session(sid)


def sch_map(report):
    net = parse_protel_netlist(report["net"])
    if net["conflicts"] or not net["pin_index"]:
        raise ValueError("导出网表有冲突或没有接线")
    return {(ref,pin):name for ref,items in net["pin_index"].items() for pin,name in items.items()}


def export_netlist(job,sch):
    """Keep editor line endings verbatim, including CRLF on Windows."""
    target=job/"schematic.net"
    target.write_bytes(sch["net"].encode("utf8"))
    if sch_map({"net":target.read_text(encoding="utf-8-sig")})!=sch_map(sch):
        raise ValueError("保存后的网表无法复现编辑器引脚映射")


def confirm_netlist(invoke,sch,expected,step):
    """Read-only retry for a stale export. Never replay a drawing operation."""
    for retry in range(4):
        try:
            observed=sch_map(sch)
        except ValueError:
            observed={}
        if observed==expected:
            return sch
        if retry<3:
            step(f"等待网表索引 · 已读 {len(observed)}/{len(expected)} 脚，仅读取第 {retry+1} 次")
            time.sleep(0.4*(retry+1))
            sch=invoke("check",{"board":False})["sch"]
    bad=sorted(k for k in expected.keys()|observed.keys() if expected.get(k)!=observed.get(k))
    raise ValueError("原理图回读的引脚与目标网络不一致，停止。差异引脚 "+
                     "、".join(".".join(k) for k in bad[:10]))


def pcb_map(pads):
    nets={}
    for ref,pin,name in pads:
        key=ref,pin
        if key in nets and nets[key]!=name:
            raise ValueError(f"同一焊盘有冲突的网络 {ref}.{pin}")
        nets[key]=name
    return {k:v for k,v in nets.items() if v}


def _validate(folder):
    folder=folder.resolve()
    for ext in ("*.esch2","*.epcb2"):
        for file in folder.rglob(ext):
            v=lceda.run(["format","validate","--file",file.as_posix(),"--max-problems","3"])
            if not v.get("ok"):
                raise ValueError(file.name+" 格式不通过 "+str(v.get("problems"))[:280])


def _router(placed, plan, oled, cfg):
    keepouts=[]
    for ref in oled:
        x,y=plan["positions"][ref]
        from .placement import turn
        angle=plan.get("rotations",{}).get(ref,0)
        for u in (-458.66,458.66):
            for v in (22.05,959.05):
                dx,dy=turn(u,v,angle)
                keepouts.append((x+dx,y+dy,51+(cfg or {}).get("holeClearance",30)))
    router=Router(placed["pads"],plan["bounds"],keepouts,cfg)
    router.check_arrival=plan.get("checkArrival",False)
    return router


def _route(placed, plan, oled, cfg=None, progress=None, *, strategy=None, record=None):
    router=_router(placed,plan,oled,cfg)
    if strategy:
        return router.candidates(progress,strategy=strategy,record=record)
    return router.candidates(progress) if cfg else router.run()



def align_gpio(ioc, exported, expected):
    """Plan only unambiguous label matches on the known F103C8 LQFP48."""
    fields = _read_ioc(ioc)
    # Real STM32CubeMX files put the family in Mcu.Name (e.g.
    # "STM32F103C(8-B)Tx") and the selected part in Mcu.UserName.
    mcu_names = {str(fields.get(k, "")).upper() for k in ("Mcu.Name", "Mcu.UserName")}
    if (not (mcu_names & {"STM32F103C8TX", "STM32F103C8T6"}) or
            fields.get("Mcu.Package","").upper() != "LQFP48"):
        raise ValueError("改脚目前只支持 STM32F103C8Tx / C8T6 的 LQFP48 配置")
    parts=parse_protel_netlist(exported)["components"]
    compatible = [c for c in parts if c["parttype"].upper()=="STM32F103C8T6"
                  and c["footprint"].upper().startswith(("LQFP48","LQFP-48"))]
    if len(compatible)!=1:
        raise ValueError("需要唯一的 STM32F103C8T6 / LQFP48 主控")
    ref=compatible[0]["designator"].upper()
    pins=json.loads((ROOT/"hardware/lqfp48.json").read_text(encoding="utf8"))
    gpio={str(v):k for k,v in pins.items() if re.fullmatch(r"P[AB]\d+",k)
          and k not in ("PA11","PA12","PA13","PA14","PA15","PB2","PB3","PB4")}
    declared=[v for k,v in fields.items() if re.fullmatch(r"Mcu\.Pin\d+",k)]
    used={p.split("-")[0] for p in declared}
    moves=[]
    labels=set()
    checked=0
    for pin in declared:
        label=_pin_field(fields,pin,"GPIO_Label")
        if not label or _pin_field(fields,pin,"Signal") not in ("GPIO_Input","GPIO_Output"):
            continue
        if label in labels:
            raise ValueError("GPIO 标签重复 "+label)
        labels.add(label)
        current=[n for (d,n),net in expected.items() if d==ref and net==label]
        if not current:
            continue
        if len(current)!=1:
            raise ValueError("网络关联多个主控引脚 "+label)
        old=current[0]
        target=pin.split("-")[0]
        new=str(pins.get(target))
        checked+=1
        if old==new:
            continue
        if (old not in gpio or new not in gpio or gpio[old] in used or
            (ref,new) in expected or any(m["toPin"]==new for m in moves) or
            label.upper() in ("GND","VDD","3V3","VSS","VCC","5V","VBAT")):
            raise ValueError(label+" 涉及保留脚、已用引脚或电源网络，停止自动修改")
        moves.append(dict(ref=ref,net=label,fromPin=old,toPin=new,old=gpio[old],new=target))
    if not checked:
        raise ValueError("未找到与网络名称完全一致的 GPIO 标签")
    return moves

def _prepare(source=DEMO, *, route=True, rename=None, ioc=None, rules=None, output=DEFAULT_OUT, progress=None):
    source = Path(source).expanduser().resolve(strict=True)
    ext=source.suffix.lower()
    if not source.is_file() or ext not in (".json",".net",".netlist",".epro2",".eprj3",".eprj2"):
        raise ValueError("需要嘉立创 JSON 网表、Protel .net 或 .epro2 / .eprj3 / .eprj2 工程文件")
    if rename and (not isinstance(rename,(list,tuple)) or len(rename)!=2 or
                   any(not isinstance(n,str) or not NET.fullmatch(n) for n in rename) or
                   rename[0].casefold()==rename[1].casefold()):
        raise ValueError("请输入两个不同的网络名")
    new = ext in (".json",".net",".netlist")
    if ioc:
        ioc=Path(ioc).resolve(strict=True)
        if ioc.suffix.lower()!=".ioc" or not ioc.is_file() or ioc.stat().st_size>2*1024*1024 or rename:
            raise ValueError("请选择有效的 .ioc 文件，改脚和改名请分开执行")
    if not new and not route and not rename and not ioc:
        raise ValueError("已有工程请选择网络改名、按 .ioc 改脚或空白 PCB 布线")
    if rules and not route:
        raise ValueError("仅原理图模式无需 PCB 规则文件")
    if rules:
        rules=Path(rules).resolve(strict=True)
    example=ROOT/"examples/design-demo-complex"
    if route and not rules and source==(example/"EDA/DeepLoop/DeepLoop.eprj3").resolve():
        rules=example/"deeploop-rules.json"
    cfg=load_rules(rules) if route else None
    output=Path(output).resolve()
    if ext==".eprj3" and output.is_relative_to(source.parent):
        raise ValueError("输出位置必须在源工程目录以外")
    files = _files(source)
    if sum(f.stat().st_size for f in files)>200*1024*1024:
        raise ValueError("源工程超过 200 MiB")
    return source,ioc,rules,cfg,output,files


def build(source=DEMO, *, route=True, rename=None, ioc=None, rules=None, output=DEFAULT_OUT,
          progress=None, strategy=None, idea=False, layout_only=False, resume=None):
    if layout_only or resume is not None:
        if not route or idea!="system" or not rules or rename or ioc or (layout_only and (resume is not None or strategy)):
            raise ValueError("分阶段布线仅支持带原始规则的组合工程")
    if strategy is not None:
        from .route_ai import Request,Replay
        if not route or not isinstance(strategy,(Request,Replay)):
            raise ValueError("AI 规划仅支持 PCB 布线，请检查配置")
    source,ioc,rules,cfg,output,files=_prepare(source,route=route,rename=rename,ioc=ioc,rules=rules,output=output)
    ext=source.suffix.lower()
    new=ext in (".json",".net",".netlist")
    if (layout_only and not new) or (resume is not None and ext!=".eprj3"):
        raise ValueError("底稿需要网表生成，续布需要已保存的布局工程")
    before = {f:digest(f) for f in files}
    if rules:
        before[rules]=digest(rules)
    if ioc:
        before[ioc]=digest(ioc)
    output.mkdir(parents=True,exist_ok=True)
    job = Path(tempfile.mkdtemp(prefix=time.strftime("CP-%Y%m%d-%H%M%S-"), dir=output))
    base = job/"layout-only" if route else job
    folder = base/("ChipPilot" if new or resume is not None else "Copy")
    folder.mkdir(parents=True)
    report={"source":source.name,"sourceSHA256":before[source],"directory":str(job),
            "mode":"generate" if new else "copy",
            "router":"ChipPilot A* / 2 layers" if route and not layout_only else None,"rename":rename,"stages":[]}
    def step(msg):
        report["stages"].append(msg)
        if progress:
            progress(msg)
    try:
        step("准备独立副本")
        if new:
            project, pins = generate(source,folder,idea=idea) if idea else generate(source,folder)
            _validate(folder)
            expected={(ref,pin):v for ref,items in pins.items() for pin,v in items.items() if v}
            if rename:
                if rename[0] not in expected.values() or rename[1] in expected.values():
                    raise ValueError("网络不存在或新网络名已占用")
                expected={k:(rename[1] if v==rename[0] else v) for k,v in expected.items()}
                pins={r:{k:(rename[1] if v==rename[0] else v) for k,v in row.items()} for r,row in pins.items()}
        elif ext==".epro2":
            pins=None
            project=unpack_archive(source,folder)
        else:
            pins=None
            for f in files:
                dest=folder/f.relative_to(source.parent)
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(f,dest)
                if digest(dest)!=before[f]:
                    raise ValueError("源文件正在变化，请保存关闭后重试")
            project=folder/source.name
        report["project"]=str(project)
        with session(project) as invoke:
            step("绘制原理图" if new else "读取副本原理图")
            sch=invoke("draw",{"pins":pins,"idea":idea,"r1":bool(pins and set(pins)==set(R1))})
            if not new:
                expected=sch_map(sch)
                if rename:
                    step("修改副本中的网络")
                    expected={k:(rename[1] if v==rename[0] else v) for k,v in expected.items()}
                    sch=invoke("draw",{"rename":rename})
            if ioc:
                step("按 .ioc 的 GPIO 标签匹配主控引脚")
                sch=confirm_netlist(invoke,sch,expected,step)
                moves=align_gpio(ioc,sch["net"],expected)
                report.update(moves=moves,ioc=ioc.name,iocSHA256=before[ioc])
                if moves:
                    (job/"before.net").write_bytes(sch["net"].encode("utf8"))
                    for m in moves:
                        del expected[m["ref"],m["fromPin"]]
                        expected[m["ref"],m["toPin"]]=m["net"]
                    sch=invoke("draw",{"moves":moves})
            sch=confirm_netlist(invoke,sch,expected,step)
            export_netlist(job,sch)
            report.update(nets=len(set(expected.values())),pins=len(expected),wires=sch["wires"])
            if resume is not None:
                step("复核已保存的布局与焊盘，保留器件位置")
                measured=invoke("check",{"board":True,"inspect":True})["pcb"]
                plan=resume
                placed=unwired_layout(measured,plan,expected)
                oled=[]  # The system board uses a cable header, no panel mounting holes.
                store(job/"placement.json",dict(plan,**placed))
                store(job/"constraints.json",cfg)
                report.update(components=placed["count"],zones=plan["zones"],iterations=[],
                              resumed=True,decoupling=plan["decoupling"])
            elif route:
                step("同步封装并读取实际焊盘")
                net=parse_protel_netlist(sch["net"])
                parts={c["designator"]:c for c in net["components"]}
                if not parts or len(parts)>32:
                    raise ValueError("布线仅支持 1–32 个器件")
                local=invoke("survey",{})["pads"]
                if pcb_map((p["ref"],p["pin"],p["net"]) for p in local)!=expected:
                    raise ValueError("同步后的封装网络与原理图不一致")
                step("按功能分区摆放器件并匹配去耦电容")
                cfg["criticalRefs"]=sorted(set(cfg["criticalRefs"]) | {
                    k for k,v in parts.items() if re.search(r"DDR|SDRAM|RF_FRONT|TRANSCEIVER",v.get("parttype",""),re.I)})
                plan=layout(parts,expected,cfg,local)
                cfg["decoupling"]=plan.get("decoupling",cfg["decoupling"])
                report["decoupling"]=cfg["decoupling"]
                store(job/"constraints.json",cfg)
                oled=[ref for ref,c in parts.items() if "OLED-TH_L27.8" in c["footprint"]]
                if idea=="system" and "LED4" in parts:
                    # Four rows have too little inter-row space for text. Reserve
                    # two aligned side columns, still checked against every pad.
                    silk=plan.setdefault("silk",{})
                    for i in range(1,5):
                        for ref,offset in [(f"LED{i}",85),(f"R{i+6}",-195)]:
                            x,y=plan["positions"][ref]
                            silk[ref]=[x+offset,y+24]
                placed=invoke("place",plan)
                if idea=="system":
                    placed["pads"].sort(key=lambda p:(p["ref"],int(p["pin"])))
                    plan["checkArrival"]=True
                store(job/"placement.json",dict(**placed,**plan))
                padnet=pcb_map((p["ref"],p["pin"],p["net"]) for p in placed["pads"])
                if padnet!=expected:
                    raise ValueError("焊盘与原理图不一致，已停止布线")
                report.update(components=placed["count"],zones=plan["zones"],iterations=[])
        if route and not layout_only:
            step("先关键网络后普通网络，按主干和分支规划并比较候选路径")
            source_folder=folder
            ranked=[]
            def evaluate(index,path):
                nonlocal project
                # Each DRC attempt starts at the same saved, unwired layout.
                folder=job/("route-"+str(index+1))/source_folder.name
                shutil.copytree(source_folder,folder)
                project=folder/project.name
                report.update(project=str(project),plannedLines=len(path["lines"]))
                store(job/"routes.json",path)
                step(f"候选 {index+1} · 写入铜线、分支倒角、泪滴、过孔及参考铜层，核验 DRC")
                with session(project) as invoke:
                    written=invoke("route",{k:path[k] for k in ("lines","vias","bevels","teardrops","reference","edge","bounds")})
                    preliminary=invoke("check",{"board":True})["pcb"]
                    verify_geometry(path,preliminary)
                    if pcb_map(preliminary["pads"])!=expected:
                        raise ValueError("候选 PCB 与目标网表不一致")
                try:
                    contacts=plane_contacts(path,preliminary)
                except ValueError as exc:
                    report["iterations"].append(dict(candidate=path["selected"],error=str(exc),drc=preliminary["drc"],unrouted=preliminary["unrouted"]))
                    return None
                prelim_audit=audit(dict(path,lines=preliminary["tracks"],vias=preliminary["drills"],bevels=preliminary["bevels"],teardrops=preliminary["teardrops"]),
                                   preliminary["padGeometry"],plane_contacts=contacts)
                inspection=screen(path,preliminary,preliminary["padGeometry"])
                try:
                    enforce_reference(path,preliminary,inspection["reference"])
                except ValueError as exc:
                    report["iterations"].append(dict(candidate=path["selected"],error=str(exc),screen=inspection,drc=preliminary["drc"],unrouted=preliminary["unrouted"]))
                    return None
                problems=inspection["reference"].get("uncovered",{})
                grade=(preliminary["unrouted"],len(preliminary["drc"]),
                       len(inspection["silkscreen"]["issues"]),
                       sum(count for n,count in problems.items() if path["rules"][n]["class"]=="clock"),
                       sum(count for n,count in problems.items() if n in inspection["critical"]),
                       len(inspection["parallelRisks"]),
                       penalty(inspection["routing"]),
                       len(inspection["reference"].get("bottomSignals",[])),
                       sum(problems.values()))
                report["iterations"].append(dict(candidate=path["selected"],drc=preliminary["drc"],
                    unrouted=preliminary["unrouted"],score=path["audit"]["score"],screen=inspection,
                    corners=prelim_audit["corners"],groundDrops=len(contacts)))
                return (grade,index,project,path,written)
            from . import route_ai
            multi=bool(strategy and (strategy.rounds>1 or
                isinstance(strategy,route_ai.Replay) and strategy.has_cycles))
            if strategy:
                report["aiRouting"]={}
            if multi:
                from .iteration import cycle
                winner=cycle(lambda:_router(placed,plan,oled,cfg),strategy,evaluate,report,step,
                             lambda:store(job/"iterations.json",report["aiRouting"]))
                ranked.append(winner)
            else:
                candidates=_route(placed,plan,oled,cfg,step,strategy=strategy,record=report.get("aiRouting"))
                for index,path in enumerate(candidates):
                    checked_path=evaluate(index,path)
                    if checked_path:
                        ranked.append(checked_path)
                        if not any(checked_path[0]) and not strategy:
                            break
                    if index+1<len(candidates):
                        step("保留结果并核验下一组路径")
            if not ranked:
                raise ValueError("参考地校验失败。"+report["iterations"][-1]["error"])
            _,_,project,path,written=min(ranked,key=lambda item:item[:2])
            folder=project.parent
            store(job/"routes.json",path)
            report.update(project=str(project),plannedLines=len(path["lines"]),
                          selected=path["selected"],order=path["order"],attempts=path["attempts"])
            report.update(written)
            if strategy and not multi:
                meta=report["aiRouting"]
                meta["selected"]="ai" if path["selected"]>cfg["passes"] else "local"
                meta["selectedPass"]=path["selected"]
                meta["selectedFocus"]=path["attempts"][path["selected"]-1].get("focus",[])
                if meta["selected"]=="ai":
                    reason="AI 引导候选通过筛选并入选"
                elif not meta["feasible"]:
                    reason="AI 引导候选未通过本地规则，保留本地方案"
                elif not meta["unique"]:
                    reason="AI 可行候选与已有走线相同，保留本地方案"
                else:
                    reason="按飞线、DRC、回流风险及综合代价比较，保留本地方案"
                meta["decision"]=reason
                step(reason)
        if new:
            step("核验保存后的图纸格式")
            complete_text_style(folder)
            _validate(folder)
            report["formatVerified"]=True
        step("从磁盘重开并核验网表、飞线和 DRC" if route else "从磁盘重开并核验原理图网表和 DRC")
        with session(project) as invoke:
            options={"board":route}
            if layout_only:
                options["inspect"]=True
            elif idea=="system" and route:
                options["measureOutline"]=True
            checked=invoke("check",options)
            if idea=="system" and route:
                report["measuredMm"]=verify_outline(checked["pcb"]["outlines"],plan["bounds"])
            checked["sch"]=confirm_netlist(invoke,checked["sch"],expected,step)
            step("导出设计预览")
            try:
                preview=invoke("preview",{"board":route})
                report["previews"]=[]
                for key in ("schematic","board"):
                    blob = preview.get(key,{}).get("data")
                    if blob:
                        raw=base64.b64decode(blob,validate=True)
                        if raw.startswith(b"\x89PNG\r\n\x1a\n"):
                            (job/(key+".png")).write_bytes(raw)
                            report["previews"].append(key+".png")
            except (lceda.LcedaError,ValueError) as exc:
                report["previewError"]=str(exc)
        if sch_map(checked["sch"])!=expected:
            raise ValueError("重新打开后原理图网表不一致")
        if idea:
            export_netlist(job,checked["sch"])
        report["schematicDRC"]=checked["sch"]["drc"]
        if layout_only:
            measured=checked["pcb"]
            placed=unwired_layout(measured,dict(plan,**placed),expected)
            store(job/"placement.json",dict(plan,**placed))
            store(job/"layout-check.json",measured)
            report.update(status="layout",unrouted=measured["unrouted"],layoutDRC=measured["drc"],
                          netlistVerified=True,productionApproved=False)
            step("布局底稿已回读，等待生成采购清单")
            return report
        if route:
            verify_saved(job,project,checked,expected,path,cfg,report,step)
            if multi:
                if report["pcbDRC"] or report["unrouted"]:
                    raise ValueError("迭代结果重开后存在 PCB DRC 或飞线，拒绝交付")
                if report["aiRouting"].get("stopped"):
                    report["notice"]=report["aiRouting"]["stopped"]
        if not new and not route:
            report["notice"]="仅修改原理图副本。已有 PCB 未同步，请在嘉立创中检查变更。"
        report["status"]="review" if (report["schematicDRC"] or report.get("pcbDRC")
            or report.get("unrouted") or report.get("screening",{}).get("warnings")
            or (not new and not route)
            or report.get("aiRouting",{}).get("stopped","").startswith("接口异常")) else "checked"
        if route:
            from .studio import snapshot, save_review
            save_review(job/"review.html",snapshot(job,report))
        step("回读完成")
        return report
    except Exception as exc:
        report.update(status="failed",error=str(exc))
        raise RuntimeError(f"{exc}（报告在 {job / 'report.json'}）") from exc
    finally:
        report["originalUnchanged"]=all(f.is_file() and digest(f)==v for f,v in before.items())
        store(job/"report.json",report)
        if report["originalUnchanged"] and report.get("status") in ("checked","review") and route:
            from .studio import seal
            try:
                seal(job,report)
            except (ValueError,OSError) as exc:
                report.update(deliveryError=str(exc),status="review")
                store(job/"report.json",report)
        if not report["originalUnchanged"]:
            raise RuntimeError("运行期间源文件发生变化，请检查源目录")


def verify_outline(outlines,bounds):
    """Compare the reopened rectangular contour with the requested mil dimensions."""
    w,h=bounds
    if len(outlines)!=1:
        raise ValueError("板框数量不符")
    vertices=outlines[0].get("polygon",{}).get("polygon",[])
    wanted=[0,0,"L",w,0,w,-h,0,-h,0,0]
    if (not isinstance(vertices,list) or len(vertices)!=len(wanted) or
            not all(a==b if b=="L" else type(a) in (int,float) and abs(a-b)<=.01
                    for a,b in zip(vertices,wanted))):
        raise ValueError("实际板框与设计尺寸不一致")
    return [round(vertices[3]*.0254,4),round(-vertices[6]*.0254,4)]


def unwired_layout(pcb,plan,expected):
    """Reject a changed or partially routed board before using the saved placement."""
    verify_outline(pcb["outlines"],plan["bounds"])
    # Pro 4.1.128 includes the footprint pads in PrimitivePad.getAll().
    if (pcb["tracks"] or pcb["drills"] or pcb["lines"] or pcb["vias"] or
            any(pcb["extra"].get(k) != 0 for k in ("Arc","Region","Fill","Pour")) or
            pcb["extra"].get("Pad")!=len(pcb["padGeometry"]) or
            pcb["extra"].get("Polyline")!=1):
        raise ValueError("底稿含走线、过孔、额外铜皮或板框异常，拒绝覆盖")
    if pcb_map(pcb["pads"])!=expected:
        raise ValueError("已布局 PCB 与原理图焊盘网络不一致")
    def geometry(pads):
        return sorted((p["ref"],int(p["pin"]),p["net"] or "",p["layer"],
                       round(p["x"],3),round(p["y"],3),round(p["rotation"]%360,3),
                       json.dumps(p["shape"],sort_keys=True)) for p in pads)
    pads=pcb["padGeometry"]
    if geometry(pads)!=geometry(plan["pads"]) or {p["ref"] for p in pads}!=set(plan["positions"]):
        raise ValueError("底稿焊盘位置、封装或网络已改变，请重新生成方案")
    return dict(count=len(plan["positions"]),pads=sorted(pads,key=lambda p:(p["ref"],int(p["pin"]))))


def verify_saved(job,project,checked,expected,path,cfg,report,step):
    """Apply the same independent readback checks to generation and restoration."""
    pcb=checked["pcb"]
    store(job/"pcb-check.json",pcb)
    if pcb_map(pcb["pads"])!=expected:
        raise ValueError("重新打开后 PCB 焊盘与目标网表不一致")
    verify_geometry(path,pcb)
    actual=dict(path,lines=pcb["tracks"],vias=pcb["drills"],bevels=pcb["bevels"],teardrops=pcb["teardrops"])
    step("比较实际铜线连通、丝印、地铜投影与邻线风险")
    contacts=plane_contacts(path,pcb)
    verified=audit(actual,pcb["padGeometry"],plane_contacts=contacts)
    verified["verifiedGroundDrops"]=len(contacts)
    verified.update(priority=path["priority"],order=path["order"],dropReport=path["dropReport"])
    verified["finishing"]=path.get("finishing")
    verified["supply"]=dict(profile=cfg.get("currentProfile"),bands=cfg["currentBands"],
        missingLoads=[n for n,r in path["rules"].items() if r["class"]=="power" and "currentA" not in r])
    verified["decoupling"]=[]
    for entry in path["paths"]:
        if entry["role"]!="bypass":
            continue
        from math import hypot
        start=entry["first"]
        local=path["lines"][start:start+entry["count"]]
        distance=sum(hypot(a-x,b-y) for _,_,x,y,a,b,_ in local)
        verified["decoupling"].append(dict(capacitor=entry["capacitor"],powerPin=entry["powerPin"],
                                           net=entry["net"],lengthMil=round(distance,3),
                                           fromSource=entry.get("fromSource",False),vias=entry["vias"]))
    inspection=screen(actual,pcb,pcb["padGeometry"])
    enforce_reference(actual,pcb,inspection["reference"])
    verified["referenceOnly"]=path.get("referenceOnly",False)
    if any(p["lengthMil"]>180 for p in verified["decoupling"]):
        inspection["warnings"].append("去耦支路超过 180 mil，需复核电源环路")
    report.update(layoutAudit=verified,netlistVerified=True,screening=inspection,
                  ruleSummary=path["rules"],productionApproved=False)
    checks=dict(
        netlist=dict(scope="原理图端点、PCB 焊盘和走线连通比对，不含全器件与模型级 LVS",
                     pins=len(expected),nets=len(set(expected.values())),matched=True),
        drc=dict(schematic=report["schematicDRC"],pcb=pcb["drc"],unrouted=pcb["unrouted"]),
        copper=verified,screening=inspection,netlistVerified=True,geometryVerified=True,
        classes=path["rules"],attempts=path["attempts"],selected=path["selected"])
    if "aiRouting" in report:
        checks["aiRouting"]=report["aiRouting"]
    store(job/"engineering.json",checks)
    report.update(lines=pcb["lines"],vias=pcb["vias"],geometryVerified=True,
                  unrouted=pcb["unrouted"],pcbDRC=pcb["drc"])
    pcb_view.save(job/"copper.html",[pcb_view.board(project.stem,pcb,report,path["bounds"])])


def main():
    ap=argparse.ArgumentParser(description="ChipPilot 本地工程副本绘图与走线")
    ap.add_argument("source",nargs="?",default=str(DEMO))
    ap.add_argument("--preflight", action="store_true", help="只读检查输入与本机环境")
    ap.add_argument("--out",default=str(DEFAULT_OUT))
    ap.add_argument("--schematic-only",action="store_true")
    ap.add_argument("--rules",help="本地 JSON 布线规则覆盖文件")
    ap.add_argument("--ioc",help="依据 .ioc 中同名 GPIO 标签调整 F103 引脚")
    ap.add_argument("--rename",nargs=2,metavar=("FROM","TO"))
    ap.add_argument("--ai-replay",type=Path,help="从相同布局及规则的报告离线复用 AI 策略")
    ap.add_argument("--ai-route", action="store_true",help="向已配置的 AI 接口发送编号化布线摘要，追加引导寻路")
    ap.add_argument("--ai-rounds",type=int,help="最多 1–6 次 API 请求，2 轮以上启用 DRC 反馈")
    ap.add_argument("--ai-goal",choices=["balanced","return","compact","vias"])
    ap.add_argument("--ai-note",help="可选偏好说明，会发送到 AI 服务，使用 [网名] 引用网络")
    args=ap.parse_args()
    try:
        strategy=None
        if args.ai_replay:
            from .route_ai import Replay
            if args.ai_route or args.ai_rounds is not None or args.ai_note or args.ai_goal or args.schematic_only:
                raise ValueError("离线复用策略不能与其他 AI 选项或仅原理图同时使用")
            strategy=Replay(args.ai_replay.resolve(strict=True))
            print("离线复用 AI 策略，未请求模型")
        elif args.ai_route:
            from . import ai,route_ai
            if args.schematic_only:
                raise ValueError("仅原理图不能使用 AI 布线")
            strategy=route_ai.Request(ai.resolve_config(),args.ai_goal or "balanced",args.ai_note or "",args.ai_rounds if args.ai_rounds is not None else 1)
            print("AI 布线",strategy.config.provider,strategy.config.model,"预检不调用 API" if args.preflight else "将发送编号化网络摘要与偏好")
        elif args.ai_rounds is not None or args.ai_note or args.ai_goal:
            raise ValueError("使用 AI 偏好需要 --ai-route")
        if args.preflight:
            from .preflight import inspect
            result=inspect(args.source,route=not args.schematic_only,rename=args.rename,
                           ioc=args.ioc,rules=args.rules,output=args.out)
            print(json.dumps(result,ensure_ascii=False,indent=2))
            return 0 if result["ready"] else 1
        report=build(args.source,output=args.out,rules=args.rules,ioc=args.ioc,rename=args.rename,route=not args.schematic_only,
                     strategy=strategy,progress=lambda msg:print(msg,flush=True))
    except Exception as exc:
        print("生成失败",exc)
        return 1
    print("工程",report["project"],"\n报告",Path(report["directory"])/"report.json")
    print("网络",report["nets"],"引脚",report["pins"],"飞线",report.get("unrouted","未检查"),
          "状态",report["status"])
    if report.get("deliveryError"):
        print("交付封装失败",report["deliveryError"])
    if "screening" in report:
        print("离线复盘",Path(report["directory"])/"review.html")
        s=report["screening"]
        print("候选轮次",report["selected"],"铜线总长 %.2f mm"%(report["layoutAudit"]["length"]*.0254),
              "过孔",report["vias"],"电气预检",Path(report["directory"])/"engineering.json")
        angles=report["layoutAudit"]["corners"]
        print("转角检查通过，分支接点",angles["junctions"],"个，已倒角",angles["beveledSectors"],"处")
        q=s["routing"]
        print("泪滴",report["layoutAudit"]["dropReport"]["count"],"处，信号顶层占比",q["topSignalPercent"],"%")
        ref=s["reference"]
        if ref.get("referenceOnly"):
            print("底层地铜",ref["regions"],"个连通区，信号投影",ref["samples"],"点，排除同网通孔引出区",
                  ref["excludedPadEscapes"],"点，高速及敏感网检查",len(ref["criticalCorridors"]),"条")
        for note in s["warnings"]:
            print("复核",note)
        if s["unbudgeted"]:
            print("缺少完整电流与压降预算",", ".join(s["unbudgeted"]))
        print("已完成本地几何与连接检查，SI/PI/EMC 和投板条件需另行验证。")
    return 0 if report["status"]=="checked" else 2


if __name__ == "__main__":
    raise SystemExit(main())
