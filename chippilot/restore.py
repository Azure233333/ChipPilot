"""Restore one missing interval, only with a matching previously checked layout."""
import argparse
import json
import math
from pathlib import Path
import shutil
import tempfile
import time

from . import board_check, copper, design, studio

EXAMPLES=design.ROOT/"examples/board-check"


def _planes(pcb):
    return [[p["net"],p["layer"],p["style"],p["outline"]] for p in pcb["planes"]]


def baseline(key,root=design.DEFAULT_OUT):
    if key in ("R1","DeepLoop"):
        return studio.load(EXAMPLES/(key+"-baseline.json"))
    job=studio.resolve_job(root,key)
    r=studio.verify(job)
    if r.get("mode")=="inspect" or r["pcbDRC"] or r["unrouted"] or not r["netlistVerified"]:
        raise ValueError("基准需要回读一致、PCB DRC 和飞线均为零的生成记录")
    p=studio.load(job/"pcb-check.json")
    return dict(name=key,routes=studio.load(job/"routes.json"),pads=p["padGeometry"],
                outlines=_planes(p),constraints=studio.load(job/"constraints.json"))


def _fixed(ref,checked):
    pcb=checked["pcb"]
    expected=design.sch_map(checked["sch"])
    if expected!=design.pcb_map(pcb["pads"]):
        raise ValueError("原理图和 PCB 引脚网络不同，禁止补线")
    def ordered(rows):
        return sorted(rows,key=lambda p:(p["ref"],p["pin"],p["x"],p["y"]))
    if ordered(ref["pads"])!=ordered(pcb["padGeometry"]):
        raise ValueError("器件焊盘或版图位置与基准不同")
    if ref["outlines"]!=_planes(pcb):
        raise ValueError("铺铜边界与基准不同")
    w,h=ref["routes"]["bounds"]
    raw=checked.get("outlines",[])
    if len(raw)!=1 or raw[0].get("polygon",{}).get("polygon")!=[0,0,"L",w,0,w,-h,0,-h,0,0]:
        raise ValueError("仅支持与基准一致的 ChipPilot 矩形板框")
    return expected


def propose(ref,checked):
    _fixed(ref,checked)
    p=checked["pcb"]
    rat=checked["ratlines"]
    if p["unrouted"]!=1 or rat["total"]!=1 or len(rat["items"])!=1 or rat.get("hasMore"):
        raise ValueError("仅支持一处明确飞线，多处断线或无飞线时不改动")
    if any(g.get("name")!="Connection Error" for g in p["drc"]):
        raise ValueError("存在其他 PCB DRC 问题，禁止自动补线")
    r=rat["items"][0]
    net=r.get("net")
    path=ref["routes"]
    if path["rules"].get(net,{}).get("class") not in ("signal","bus") or any(
            net in g["nets"] for g in path["groups"]) or "impedanceOhm" in path["rules"][net]:
        raise ValueError("仅支持非匹配、无阻抗目标的普通信号或总线")
    x,y,u,v=r["start"]["x"],-r["start"]["y"],r["end"]["x"],-r["end"]["y"]
    if not all(math.isfinite(k) for k in (x,y,u,v)) or (x==u and y==v) or (
            x!=u and y!=v and abs(x-u)!=abs(y-v)):
        raise ValueError("缺口需要多段路径，停止直连")
    widths=[]
    for point in [(x,y),(u,v)]:
        neighbors=[l for l in p["tracks"] if l[0]==net and l[1]==1 and point in
                   (tuple(l[2:4]),tuple(l[4:6]))]
        if len(neighbors)!=1:
            raise ValueError("缺口两端必须是明确的顶层线端")
        widths.append(neighbors[0][6])
    if widths[0]!=widths[1]:
        raise ValueError("断点两端线宽不一致")
    line=[net,1,x,y,u,v,widths[0]]
    if copper.copper_coverage(path["lines"])==copper.copper_coverage(p["tracks"]):
        raise ValueError("没有可恢复的直线缺口")
    # An allowed edit must recreate exactly the approved copper coverage.
    target=dict(p,tracks=p["tracks"]+[line])
    copper.verify_geometry(path,target)
    contacts=design.plane_contacts(path,target)
    copper.audit(dict(path,lines=target["tracks"],vias=target["drills"]),p["padGeometry"],plane_contacts=contacts)
    return line


def run(source,*,key="R1",output=design.DEFAULT_OUT,progress=None):
    src,out,files=board_check.prepare(source,output)
    if src.suffix.lower()!=".eprj3":
        raise ValueError("补线仅接收已保存的 ChipPilot .eprj3 工程")
    ref=baseline(key)
    path=ref["routes"]
    before={f:design.digest(f) for f in files}
    out.mkdir(parents=True,exist_ok=True)
    job=Path(tempfile.mkdtemp(prefix=time.strftime("CP-%Y%m%d-%H%M%S-"),dir=out))
    folder=job/"route-1/Copy"
    project=folder/src.name
    r=dict(mode="restore",stages=[],directory=str(job),source=src.name,sourceSHA256=before[src],
           project=str(project),productionApproved=False,previews=[],baseline=key)
    def step(text):
        r["stages"].append(text)
        if progress:
            progress(text)
    try:
        step("创建独立副本，检查飞线及基准工程")
        for file in files:
            dest=folder/file.relative_to(src.parent)
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(file,dest)
            if design.digest(dest)!=before[file]:
                raise ValueError("复制期间源工程发生变化")
        options={"board":True,"restore":True}
        with design.session(project) as invoke:
            checked=invoke("check",options)
            line=propose(ref,checked)
            expected=design.sch_map(checked["sch"])
            step(f"恢复 {line[0]} 一段顶层线，线宽 {line[6]} mil")
            r["restored"]=dict(segment=line,lengthMil=round(math.hypot(line[4]-line[2],line[5]-line[3]),5))
            if not invoke("restore",{"segment":line}).get("saved"):
                raise ValueError("恢复未保存")
        step("重开补线副本，重新运行 DRC、飞线、铺铜和逐脚比对")
        with design.session(project) as invoke:
            actual=invoke("check",options)
        pcb=actual["pcb"]
        if _fixed(ref,actual)!=expected or pcb["drc"] or pcb["unrouted"]:
            raise ValueError("补线后检查未通过，副本不进入可交付列表")
        design.export_netlist(job,actual["sch"])
        design.store(job/"routes.json",path)
        design.store(job/"constraints.json",ref["constraints"])
        r.update(schematicDRC=actual["sch"]["drc"],nets=len(set(expected.values())),pins=len(expected),
                 selected=path["selected"],attempts=[],order=path["order"],components=len({k[0] for k in expected}))
        design.verify_saved(job,project,actual,expected,path,ref["constraints"],r,step)
        r["status"]="review"
        r["notice"]=f'按 {key} 基准恢复 {line[0]} 的一段顶层铜线，重开核对通过。'
        studio.save_review(job/"review.html",studio.snapshot(job,r))
        step("副本铜线与基准一致")
    except Exception as exc:
        r.update(status="failed",error=str(exc))
        raise RuntimeError(f"{exc}（任务目录 {job}）") from exc
    finally:
        r["originalUnchanged"]=all(f.is_file() and design.digest(f)==h for f,h in before.items())
        if not r["originalUnchanged"]:
            r.update(status="failed",error="检查期间源工程变化，结果无效")
        design.store(job/"report.json",r)
    if r["status"]=="failed":
        raise RuntimeError(r["error"])
    studio.seal(job,r)
    return r


def main():
    ap=argparse.ArgumentParser(description="依据已验证基准，在独立副本恢复单段缺线")
    ap.add_argument("source")
    ap.add_argument("--baseline",default="R1",help="R1、DeepLoop 或本机生成任务编号")
    args=ap.parse_args()
    try:
        r=run(args.source,key=args.baseline,progress=lambda m:print(m,flush=True))
    except Exception as exc:
        print("未交付",exc)
        return 1
    print("副本",r["project"],"PCB DRC",len(r["pcbDRC"]),"飞线",r["unrouted"],"待复核")
    return 2


if __name__=="__main__":
    raise SystemExit(main())

