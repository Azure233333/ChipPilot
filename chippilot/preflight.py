"""Read-only local compatibility checks before any editor session starts."""
import json
from collections import Counter
from . import design, eda_source, lceda
from .route_rules import resolve, classify


def _records(path, kind):
    active=False
    counts=Counter()
    with path.open(encoding="utf-8-sig") as stream:
        for row in stream:
            if not row.strip():
                continue
            head,body=row.rstrip().removesuffix("|").split("||",1)
            name=json.loads(head)["type"]
            if name=="DOCHEAD":
                active=json.loads(body)["docType"]==kind
            if active:
                counts[name]+=1
    if not counts:
        raise ValueError(path.name+" 未找到 "+kind+" 设计流")
    return counts


def inspect(source=design.DEMO, *, existing=False, route=True, ioc=None, rules=None, rename=None,
            output=design.DEFAULT_OUT):
    checks=[]
    def add(level,title,detail):
        checks.append(dict(level=level,title=title,detail=detail))
    try:
        lceda.find_cli()
        add("pass","本机环境","已找到嘉立创专业版程序，未启动会话")
    except lceda.LcedaError as exc:
        add("stop","本机环境",str(exc))
    section="输入文件"
    try:
        if existing:
            from .board_check import prepare
            if ioc or rules or rename:
                raise ValueError("体检只读取工程，请移除改名、改脚和生成规则")
            src,_,files=prepare(source,output)
            if src.suffix.lower()==".epro2":
                eda_source.archive_parts(src)
            add("pass",section,f"{src.name} · {len(files)} 个源文件")
            add("pass","只读体检","允许已有布局和铜线，将在临时副本上检查 DRC、飞线与引脚网络")
            return dict(ready=not any(c["level"]=="stop" for c in checks),checks=checks)
        source,ioc,rules,cfg,_,files=design._prepare(source,route=route,ioc=ioc,rules=rules,
                                                     rename=rename,output=output)
        ext=source.suffix.lower()
        add("pass","输入文件",f"{source.name} · {len(files)} 个工程文件")
        section="工程结构"
        names=None
        if ext in (".json",".net",".netlist"):
            catalog=json.loads(eda_source.PARTS.read_text(encoding="utf8"))["catalog"]
            parts,pins=eda_source.parse_input(source,catalog)
            nets=Counter(v for item in pins.values() for v in item.values() if v)
            names=set(nets)
            if rename:
                if rename[0] not in names or rename[1] in names:
                    raise ValueError("原网络不存在或新名称已被使用")
                names.remove(rename[0])
                names.add(rename[1])
            add("pass",section,f"{len(parts)} 个器件 · {len(names)} 个网络 · {sum(nets.values())} 个已接引脚")
            singles=[k for k,v in nets.items() if v==1]
            if singles:
                add("warn","单端网络","请确认是否预留 "+ "、".join(singles[:12]))
        elif ext==".eprj2":
            add("warn",section,"旧工程结构需在嘉立创读取副本后确认，建议先另存为 .eprj3")
        else:
            board={}
            if ext==".epro2":
                docs,_=eda_source.archive_parts(source)
                board=Counter(h["type"] for h,_ in docs["PCB"])
                sheet=Counter(h["type"] for h,_ in docs["SCH_PAGE"])
            else:
                pages=[f for f in files if f.suffix.lower()==".esch2"]
                pcbs=[f for f in files if f.suffix.lower()==".epcb2"]
                if len(pages)!=1 or (route and len(pcbs)!=1):
                    raise ValueError("请选择单图页工程，布线模式需要一个空白 PCB")
                sheet=_records(pages[0],"SCH_PAGE")
                if route:
                    board=_records(pcbs[0],"PCB")
            add("pass",section,f"原理图含 {sheet['COMPONENT']} 个器件记录，网表在副本中回读")
            if route:
                section="PCB 占用"
                found=[k for k in ("COMPONENT","LINE","VIA","FILL","POUR","POLY","PAD","ARC","TRACK") if board.get(k)]
                if found:
                    raise ValueError("检测到 "+"、".join(found)+"。请保留原板，另存一份空白 PCB 工程用于布线。")
                add("pass",section,"未发现已有元件或走线，仍需在编辑器中复核")
        if ioc:
            section="改脚配置"
            fields=design._read_ioc(ioc)
            if fields.get("Mcu.Package","").upper()!="LQFP48" or not any(
                fields.get(k,"").upper() in ("STM32F103C8TX","STM32F103C8T6") for k in ("Mcu.Name","Mcu.UserName")):
                raise ValueError("自动改脚仅支持 STM32F103C8 LQFP48，其他芯片请留空 .ioc")
            add("pass",section,"STM32F103C8 · LQFP48，实际 GPIO 映射待回读")
        if route:
            section="布线规则"
            ruleset=resolve(cfg,names) if names else None
            add("pass",section,f'{rules.name if rules else "默认规则"} · {cfg["passes"]} 轮 · {cfg["threeW"]}W · '+
                ("底层专用地铜" if cfg["referenceOnly"] else "顶层优先"))
            rails=ruleset or cfg["nets"]
            missing=[n for n,r in rails.items() if r.get("class",classify(n))=="power" and "currentA" not in r]
            if missing:
                add("warn","电流预算","、".join(missing[:12])+" 未填 currentA，仅按几何线宽规划")
    except Exception as exc:
        add("stop",section,str(exc)[:450] or "文件格式不兼容")
    return dict(ready=not any(c["level"]=="stop" for c in checks),checks=checks)

