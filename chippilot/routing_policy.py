"""Routing order and independent two-layer trace checks. All lengths in mil."""
from collections import defaultdict
from itertools import combinations
from math import hypot
import re

from .copper import segment_dist
from .route_rules import FAST

RAILS={"ground","power"}


def priorities(pads, rules, cfg):
    """Peak local fan-out around any endpoint, independent of the net's span."""
    named={p["ref"] for p in pads}
    critical=set(cfg["criticalRefs"])
    if critical-named:
        raise ValueError("指定的关键器件不存在 "+", ".join(sorted(critical-named)))
    connected=[p for p in pads if p["net"]]
    radius=cfg["densityRadius"]
    levels=defaultdict(list)
    for p in connected:
        net=p["net"]
        if re.search(r"DDR|SDRAM|DRAM_|(?:^|_)RF(?:$|_|[0-9])",net,re.I):
            critical.add(p["ref"])
        count=sum(hypot(p["x"]-q["x"],p["y"]-q["y"])<=radius for q in connected)
        levels[net].append((count,p["ref"],p["pin"]))
    result={}
    for n,pts in sorted(levels.items()):
        count,ref,pin=max(pts)
        result[n]=dict(criticalRefs=sorted({r for _,r,_ in pts if r in critical}),
                       density=count,peakPin=ref+"."+pin,kind=rules[n]["class"])
    return result


def trace_quality(path, lines, *, locate=False):
    """Measure copper centre pitch and projected signal crossings on the two layers."""
    rules=path["rules"]
    coupled={frozenset(group["nets"]) for group in path.get("groups",[]) if group["mode"]=="pair"}
    signals=[l for l in lines if rules[l[0]]["class"] not in RAILS]
    top=sum(hypot(u-x,v-y) for _,z,x,y,u,v,_ in signals if z==1)
    total=sum(hypot(u-x,v-y) for _,_,x,y,u,v,_ in signals)
    exceptions=[]
    crossings=[]
    parallel=[]
    right=0
    for (n,z,x,y,u,v,w),(m,k,a,b,c,d,t) in combinations(signals,2):
        if n==m or frozenset((n,m)) in coupled:
            continue
        dx,dy=u-x,v-y
        du,dv=c-a,d-b
        det=dx*dv-dy*du
        critical=rules[n]["class"] in FAST or rules[m]["class"] in FAST
        if det:
            if z==k:
                continue
            f=((a-x)*dv-(b-y)*du)/det
            g=((a-x)*dy-(b-y)*dx)/det
            if 0<=f<=1 and 0<=g<=1:
                if dx*du+dy*dv==0:
                    right+=1
                else:
                    crossings.append(dict(nets=[n,m],xy=[round(x+dx*f,2),round(y+dy*f,2)],critical=critical))
            continue
        length=hypot(dx,dy)
        lo,hi=sorted(((dx*(a-x)+dy*(b-y))/length,(dx*(c-x)+dy*(d-y))/length))
        run=min(length,hi)-max(0,lo)
        if run<=0:
            continue
        pitch=segment_dist((x,y),(u,v),(a,b),(c,d))
        limit=max(w,t)*path.get("threeW",3)
        if pitch+1e-5>=limit:
            continue
        item=dict(nets=[n,m],layer=z if k==z else None,pitch=round(pitch,3),
                  required=limit,span=round(run,3),critical=critical)
        if locate:
            # Project the middle of the common span onto both centrelines.
            t=(max(0,lo)+run/2)/length
            px,py=x+dx*t,y+dy*t
            f=((px-a)*du+(py-b)*dv)/(du*du+dv*dv)
            item["xy"]=[round((px+a+f*du)/2,3),round((py+b+f*dv)/2,3)]
        (exceptions if k==z else parallel).append(item)
    return dict(topSignalPercent=round(100*top/total,2) if total else None,
                topSignalMil=round(top,3),bottomSignalMil=round(total-top,3),
                pitchExceptions=exceptions,layerParallel=parallel,
                orthogonalCrossings=right,obliqueCrossings=crossings)


def penalty(quality):
    def cost(items):
        return sum(i["span"]*(5 if i["critical"] else 1) for i in items)
    return (3*quality["bottomSignalMil"] + 5*cost(quality["pitchExceptions"]) +
            12*cost(quality["layerParallel"]) + 450*len(quality["obliqueCrossings"]))


def require_spacing(path,quality):
    if not path.get("strictSignals"):
        return
    for name,reason in (("pitchExceptions",f'同层平行段不足 {path["threeW"]}W'),
                        ("layerParallel","上下层近邻平行"),
                        ("obliqueCrossings","上下层交叉偏离正交")):
        if quality[name]:
            first=quality[name][0]
            raise ValueError(" / ".join(first["nets"])+" "+reason+"，请调整布局或板厂允许的信号线宽")
