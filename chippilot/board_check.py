"""Check an existing board in a private copy without writing any editor primitive."""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
import shutil
import tempfile
import time
from collections import defaultdict

from . import design, studio, findings
from .route_rules import classify, FAST
from .routing_policy import trace_quality
from .junctions import corner_stats


def prepare(source,output=design.DEFAULT_OUT):
    src,_,_,_,out,files=design._prepare(source,output=output)
    if src.suffix.lower() not in (".eprj3",".eprj2",".epro2"):
        raise ValueError("已有布线体检需要 .eprj3、.eprj2 或单板 .epro2 工程")
    if src.suffix.lower()==".eprj3":
        for ext in (".esch2",".epcb2"):
            if len([f for f in files if f.suffix.lower()==ext])!=1:
                raise ValueError("体检需要单图页原理图和一块已布局的 PCB")
    return src,out,files


def frame(pcb,tracks,pads):
    # Preserve absolute board coordinates so that net overlays remain aligned.
    outlines=[]
    for row in pcb.get("outlines",[]):
        raw=(row.get("polygon") or {}).get("polygon",[])
        xy=[v for v in raw if v!="L"]
        if len(xy)>=6 and len(xy)%2==0 and all(type(v) in (int,float) and math.isfinite(v) for v in xy):
            points=[[x,-y] for x,y in zip(xy[::2],xy[1::2])]
            if points[0]==points[-1]:
                outlines.append(points)
    pts=[p for loop in outlines for p in loop]
    if not pts:
        pts=[[p["x"],p["y"]] for p in pads]
        for _,_,x,y,u,v,_ in tracks:
            pts.extend([[x,y],[u,v]])
    xs,ys=zip(*pts)
    pad=0 if outlines else 100
    x,y=min(xs)-pad,min(ys)-pad
    return [x,y],[max(1,max(xs)-x+pad),max(1,max(ys)-y+pad)],outlines


def analyse(checked,job_id,title):
    pcb,sch=checked["pcb"],checked["sch"]
    expected=design.sch_map(sch)
    differences=findings.compare(expected,pcb)
    pads=[]
    notes=[]
    for p in pcb["padGeometry"]:
        shape=p.get("shape")
        if (not isinstance(shape,list) or len(shape)<3 or
                not all(type(v) in (int,float) and v>0 for v in shape[1:3])):
            shape=["RECT",12,12]
            if not notes:
                notes.append("部分焊盘外形无法还原，使用位置标记")
        pads.append(dict(p,shape=shape,net=p["net"] or ""))
    if not pads:
        raise ValueError("PCB 没有封装焊盘。要生成新布局，请选择绘图与布线模式。")
    tracks=[l for l in pcb["tracks"] if l[0] and l[1] in (1,2) and l[2:4]!=l[4:6]]
    vias=[v for v in pcb["drills"] if v[0]]
    origin,bounds,outlines=frame(pcb,tracks,pads)
    names=set(expected.values())|{p["net"] for p in pads if p["net"]}|{l[0] for l in tracks+vias}
    names=sorted(names)
    stats={n:dict(length=0,lower=0,tracks=0,vias=0) for n in names}
    rules={n:dict(**{"class":classify(n)},width=None,branch=None,gap=None) for n in names}
    widths=defaultdict(set)
    for n,z,x,y,u,v,w in tracks:
        dist=math.hypot(x-u,y-v)
        stats[n]["length"]+=dist
        stats[n]["tracks"]+=1
        if z==2:
            stats[n]["lower"]+=dist
        widths[n].add(w)
    for n,values in widths.items():
        rules[n].update(width=max(values),branch=min(values),widths=sorted(values))
    for n,*_ in vias:
        stats[n]["vias"]+=1
    valid=[]
    for l in tracks:
        _,_,x,y,u,v,_=l
        if x==u or y==v or abs(u-x)==abs(v-y):
            valid.append(l)
    quality=dict(topSignalPercent=None)
    corners=None
    if len(tracks)<=1600:
        quality=trace_quality(dict(rules=rules,groups=[],threeW=3),tracks,locate=True)
        if len(valid)==len(tracks):
            corners=corner_stats(tracks)
    else:
        notes.append("直线段超过 1600，跳过近邻和转角筛查，保留编辑器 DRC")
    found=findings.issues(pcb,differences,quality)
    for n,z,x,y in (corners or {}).get("issues",[]):
        found.append(dict(kind="routing",level="warn",title="直角或锐角",detail=f"第 {z} 层，检查转弯和分叉",
                          nets=[n],xy=[x,y]))
    if not corners:
        notes.append("角度统计不可用，存在非 45° 线段或超出几何筛查范围")
    if any(r["class"]=="pair" for r in rules.values()):
        notes.append("未导入差分参数，3W 提示包含可能的组内耦合线，请按叠层复核")
    notes.append("只读体检仅统计顶底层有网络的直线段。图中省略铺铜、填充和弧线，未核验地铜连续性或电流。")
    if len(tracks)!=len(pcb["tracks"]):
        notes.append(f'另有 {len(pcb["tracks"])-len(tracks)} 段其他层、零长或无网络直线未计入')
    ref=dict(status="notChecked")
    screen=dict(critical=[n for n,r in rules.items() if r["class"] in FAST],
                reference=ref,routing=quality,unbudgeted=[],warnings=notes,productionApproved=False)
    return dict(id=job_id,name=title,status="review",inspection=True,origin=origin,bounds=bounds,
        outlines=outlines,tracks=tracks,vias=vias,pads=pads,planes=[],bevels=[],drops=[],caps=[],
        stats=stats,rules=rules,corners=corners,length=sum(s["length"] for s in stats.values()),
        priority={},order=names,pins=len(expected),selected=None,attempts=[],drc=pcb["drc"],
        sch=sch["drc"],unrouted=pcb["unrouted"],screen=screen,moves=[],differences=differences,
        findings=found,netlistVerified=not differences,extra=pcb.get("extra",{}))


def run(source,*,output=design.DEFAULT_OUT,progress=None):
    src,out,files=prepare(source,output)
    before={f:design.digest(f) for f in files}
    out.mkdir(parents=True,exist_ok=True)
    job=Path(tempfile.mkdtemp(prefix=time.strftime("CP-%Y%m%d-%H%M%S-"),dir=out))
    r=dict(source=src.name,sourceSHA256=before[src],directory=str(job),mode="inspect",
           productionApproved=False,geometryVerified=False,stages=[],previews=[])
    def step(msg):
        r["stages"].append(msg)
        if progress:
            progress(msg)
    try:
        step("复制已布线工程，仅在副本中运行检查")
        with tempfile.TemporaryDirectory(prefix="cp-inspect-",ignore_cleanup_errors=True) as td:
            folder=Path(td)/"Copy"
            folder.mkdir()
            if src.suffix.lower()==".epro2":
                project=design.unpack_archive(src,folder)
            else:
                for f in files:
                    dest=folder/f.relative_to(src.parent)
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(f,dest)
                    if design.digest(dest)!=before[f]:
                        raise ValueError("源工程发生变化，请先保存并关闭")
                project=folder/src.name
            step("读取原理图网表与实际焊盘，运行嘉立创 DRC")
            with design.session(project) as invoke:
                checked=invoke("check",{"board":True,"inspect":True})
        step("对比网络并定位错脚、飞线和间距问题")
        board=analyse(checked,job.name,src.stem)
        r.update(status="review",nets=len(board["order"]),pins=board["pins"],lines=len(board["tracks"]),
            vias=len(board["vias"]),unrouted=board["unrouted"],pcbDRC=board["drc"],schematicDRC=board["sch"],
            netlistVerified=board["netlistVerified"],differences=board["differences"],issues=len(board["findings"]),
            project=str(job/"review.html"),notice="仅检查现有板，未改线。逐脚差异 "+str(len(board["differences"]))+" 处。")
        design.store(job/"inspection.json",board)
        design.store(job/"pcb-check.json",checked["pcb"])
        design.export_netlist(job,checked["sch"])
        studio.save_review(job/"review.html",board)
        step("体检报告已生成")
    except Exception as exc:
        r.update(status="failed",error=str(exc))
        raise RuntimeError(f"{exc}（报告在 {job/'report.json'}）") from exc
    finally:
        r["originalUnchanged"]=all(f.is_file() and design.digest(f)==h for f,h in before.items())
        if not r["originalUnchanged"]:
            r.update(status="failed",error="检查期间源文件发生变化，请重新体检")
        design.store(job/"report.json",r)
    if r["status"]=="failed":
        raise RuntimeError(r["error"])
    studio.seal(job,r)
    return r


def main():
    ap=argparse.ArgumentParser(description="在临时副本上体检已布线的单板工程")
    ap.add_argument("source")
    ap.add_argument("--out",default=str(design.DEFAULT_OUT))
    a=ap.parse_args()
    try:
        r=run(a.source,output=a.out,progress=lambda msg:print(msg,flush=True))
    except Exception as exc:
        print("未完成",exc)
        return 1
    print("逐脚差异",len(r["differences"]),"PCB DRC",len(r["pcbDRC"]),"飞线",r["unrouted"])
    print("报告",r["project"])
    return 2 if r["issues"] or r["schematicDRC"] or r["pcbDRC"] else 0


if __name__=="__main__":
    raise SystemExit(main())

