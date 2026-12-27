"""Cross-probe saved schematic pins, board objects and editor diagnostics."""
from collections import defaultdict
from math import isfinite


def _point(raw,scale=1):
    if not isinstance(raw,dict):
        return None
    x,y=raw.get("x"),raw.get("y")
    if all(isinstance(v,(float,int)) and isfinite(v) for v in (x,y)):
        return [round(x*scale,4),round(-y*scale,4)]


def _leaves(items):
    for item in items:
        if item.get("list"):
            yield from _leaves(item["list"])
        else:
            yield item


def compare(expected,pcb):
    """Report every missing, added, conflicting or differently named pin."""
    actual=defaultdict(set)
    for ref,pin,n in pcb["pads"]:
        actual[ref,str(pin)].add(n or "")
    coords={(p["ref"],str(p["pin"])):[p["x"],p["y"]] for p in pcb["padGeometry"]}
    differences=[]
    for key in sorted(expected.keys()|actual.keys()):
        wanted=expected.get(key,"")
        found=actual.get(key,set())
        if (found=={wanted}) or (not wanted and not found):
            continue
        values=sorted(found)
        got=" / ".join(v or "未接" for v in values) or "缺少焊盘"
        differences.append(dict(pin=".".join(key),expected=wanted,actual=values,
             message=f'{".".join(key)} · 原理图 {wanted or "未接"}，PCB {got}',xy=coords.get(key)))
    return differences


def issues(pcb,differences,quality):
    result=[]
    ids=pcb.get("ids",{})
    def add(kind,level,title,detail,names=(),xy=None,**extras):
        result.append(dict(kind=kind,level=level,title=title,detail=detail,
            nets=list(dict.fromkeys(n for n in names if isinstance(n,str) and n)),xy=xy,**extras))
    for p in differences:
        add("pin","error","引脚网络不一致",p["message"],[*p["actual"],p["expected"]],p["xy"],pin=p["pin"])
    for r in pcb.get("ratlines",{}).get("items",[]):
        a,b=_point(r.get("start")),_point(r.get("end"))
        ends=[a,b] if a and b else []
        mid=[(x+y)/2 for x,y in zip(a,b)] if ends else None
        dist=round(float(r.get("length",0))*.0254,3)
        add("rat","error","飞线 · "+str(r.get("net") or "未命名"),
            f"未连通端点间距 {dist:g} mm，检查两端铜线与焊盘",[r.get("net")],mid,ends=ends)
    if pcb["unrouted"]>sum(i["kind"]=="rat" for i in result):
        add("rat","error","另有飞线","编辑器未列出全部端点，请在嘉立创中查看完整飞线列表")
    for issue in _leaves(pcb["drc"]):
        obj=issue.get("errorObjType") or issue.get("ruleName") or "在编辑器 DRC 面板复核"
        err=issue.get("errorType") or issue.get("rule") or issue.get("name") or "PCB DRC"
        desc={"Connection Error":"连接异常","Clearance Error":"间距不足","Netlist Error":"网表异常"}.get(err,err)
        names=[issue.get("net")]+[ids.get(i) for i in issue.get("objs",[]) if isinstance(i,str)]
        # CLI DRC positions use 10 mil units, unlike pad/track/ratline coordinates.
        add("drc","error",desc,str(obj),names,_point(issue.get("pos"),10))
    for key,label in (("pitchExceptions","平行段中心距不足"),("layerParallel","相邻层近距平行"),
                      ("obliqueCrossings","相邻层斜交")):
        for row in quality.get(key,[]):
            desc="优先调整为正交交叉" if key=="obliqueCrossings" else (
                f'中心距 {row["pitch"]} mil，筛查值 {row["required"]} mil')
            add("routing","warn",label,desc,row["nets"],row.get("xy"))
    return result

