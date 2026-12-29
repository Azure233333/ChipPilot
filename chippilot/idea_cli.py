"""Preview, reproduce or recheck a composable project without the browser."""
import argparse
import csv
import json
from pathlib import Path
from collections import Counter
from . import ai, compose, design, idea_delivery, route_ai, system_board


def load(file):
    return json.loads(file.read_text(encoding="utf-8-sig"), object_pairs_hook=route_ai.unique)


def recheck(directory):
    """Recalculate from exported snapshots only. Never run code in the project."""
    info=load(directory/"checks.json")
    if info.get("stage")=="layout":
        idea_delivery.load_layout(directory)
        return dict(stage="layout",nets=info["nets"],unrouted=info["board"]["unrouted"],
                    warning="仅验证未布线底稿完整性，待布线并复核 DRC，禁止投板")
    data=compose.validate(info["plan"])
    net=(directory/"schematic.net").read_text(encoding="utf-8-sig")
    pcb=load(directory/"pcb-check.json")
    path=load(directory/"routes.json")
    eng=load(directory/"engineering.json")
    bom=idea_delivery.collect(net,system_board.circuit(data))
    expected=Counter({p["code"]:p["count"] for p in bom})
    if data["display"]:
        expected["C5248080"]+=1
    for name in ("LCSC.csv","BOM.csv"):
        got=Counter()
        with (directory/name).open(encoding="utf-8-sig",newline="") as f:
            for row in csv.DictReader(f):
                count=int(row["数量"])
                if count<=0:
                    raise ValueError(name+" 数量异常")
                got[row["商品编号"]]+=count
        if got!=expected:
            raise ValueError(name+" 器件或数量与回读不符")
    pads=design.pcb_map(pcb["pads"])
    if (pcb["drc"] or pcb["unrouted"] or not eng["netlistVerified"] or not eng["geometryVerified"]
            or not path.get("referenceOnly") or path.get("reference")!="GND"
            or any(item.get("type") not in ("warn","info") for item in info["drc"])
            or pads!=design.sch_map({"net":net})):
        raise ValueError("检查记录、PCB 焊盘或网表不一致")
    if "outline" in info:
        bounds=info["outline"]["bounds"]
        actual_mm=design.verify_outline(pcb.get("outlines",[]),bounds)
        if (path["bounds"]!=bounds or info["board"]["measuredMm"]!=actual_mm or
                any(abs(a-b)>.001 for a,b in zip(info["outline"]["mm"],actual_mm))):
            raise ValueError("底稿、铜线与板框实测尺寸不一致")
    design.verify_geometry(path,pcb)
    actual=dict(path,lines=pcb["tracks"],vias=pcb["drills"],bevels=pcb["bevels"],teardrops=pcb["teardrops"])
    audit=design.audit(actual,pcb["padGeometry"],plane_contacts=design.plane_contacts(path,pcb))
    inspection=design.screen(actual,pcb,pcb["padGeometry"])
    design.enforce_reference(actual,pcb,inspection["reference"])
    if audit["topology"]!="connected" or inspection["silkscreen"]["issues"]:
        raise ValueError("导出铜线或丝印复验未通过")
    return dict(nets=len(set(pads.values())),pins=len(pads),parts=sum(expected.values()),
                mm=round(audit["length"]*.0254,2),review=info["review"],warnings=inspection["warnings"])


def main(argv=None):
    parser=argparse.ArgumentParser(description="ChipPilot 1.2 组合工程")
    src=parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--text",help="自然语言需求，默认本机规则")
    src.add_argument("--plan",type=Path,help="读取可编辑的选型 JSON")
    src.add_argument("--check",type=Path,help="复核工程包中的导出快照，不启动 EDA")
    src.add_argument("--route",type=Path,help="复用 v1.2 未布线底稿目录，自动布线并检查")
    parser.add_argument("--layout-only",action="store_true",help="配合 --build 只生成底稿、代码和采购单")
    parser.add_argument("--ai",action="store_true",help="将需求交给已用环境变量配置的 AI")
    parser.add_argument("--build",action="store_true",help="在 idea-runs 新建完整工程，默认仅预览")
    args=parser.parse_args(argv)
    if args.ai and args.text is None:
        parser.error("--ai 仅用于 --text")
    if (args.check is not None or args.route is not None) and args.build:
        parser.error("已有工程操作不能与 --build 同时使用")
    if args.layout_only and not args.build:
        parser.error("--layout-only 请与 --build 一起使用")
    try:
        if args.check is not None:
            print("只复核导出快照，工程若有修改请在工作台重开并运行 DRC。")
            print(json.dumps(recheck(args.check),ensure_ascii=False,indent=2))
            return 0
        def progress(msg):
            print(msg,flush=True)
        def show(result):
            print(result["review"],result["build"]["note"])
            print(*result["board"]["warnings"],sep="\n")
            if result["stage"]=="routed":
                print(f'布线已完成，飞线 {result["routing"]["initialUnrouted"]} → 0，PCB DRC 0')
            print(Path(result["directory"])/"START.html")
        if args.route is not None:
            show(idea_delivery.route_layout(args.route,progress))
            return 0
        cfg=None
        if args.ai:
            cfg=ai.resolve_config()
            if cfg is None:
                raise ValueError("请先配置 CHIPPILOT_AI_PROVIDER 和对应密钥")
        data=load(args.plan) if args.plan is not None else compose.plan(args.text,cfg)
        print(json.dumps(compose.describe(data),ensure_ascii=False,indent=2))
        if args.build:
            show(idea_delivery.build(data,progress=progress,auto_route=not args.layout_only,
                on_layout=lambda d:progress("未布线底稿已保存到 "+d["directory"])))
        return 0
    except (OSError,ValueError,KeyError,TypeError,IndexError,RecursionError) as e:
        parser.exit(1,"处理失败，"+str(e)+"\n")


if __name__=="__main__":
    raise SystemExit(main())
