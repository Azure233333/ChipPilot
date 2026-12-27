"""Local layout screening, separate from laboratory or solver sign-off."""
from math import atan2, ceil, cos, hypot, radians, sin, tan
from itertools import combinations
from .copper import pad_box, segment_dist, point_dist
from .routing_policy import trace_quality, require_spacing
from .route_rules import FAST


def contour(data):
    # PrimitivePoured.path is returned in 10 mil units in Pro 4.1.128.
    x,y=data[:2]
    points=[(x*10,-y*10)]
    i=2
    while i<len(data):
        if data[i]=="L":
            i+=1
        if data[i]=="ARC":
            a,u,v=data[i+1:i+4]
            i+=4
            sweep=radians(a)
            if abs(a)<1e-6 or abs(a)>=360:
                raise ValueError("不支持的铜区圆弧")
            k=0.5/tan(sweep/2)
            cx=(x+u)/2-(v-y)*k
            cy=(y+v)/2+(u-x)*k
            r=hypot(y-cy,x-cx)
            angle=atan2(y-cy,x-cx)
            steps=ceil(abs(a)/6)
            for j in range(1,steps):
                t=angle+j*sweep/steps
                points.append(((cx+r*cos(t))*10,-(cy+r*sin(t))*10))
        else:
            u,v=data[i:i+2]
            i+=2
        x,y=u,v
        points.append((x*10,-y*10))
    return points


def contains(ring,x,y):
    inside=False
    a,b=ring[-1]
    for u,v in ring:
        if (b>y)!=(v>y) and x<(u-a)*(y-b)/(v-b)+a:
            inside=not inside
        a,b=u,v
    return inside


def plane_contacts(path,pcb):
    """Only join verified ground drops on the *same* saved polygon.
    Require contact at the annulus, not a point inside an empty drilled hole.
    """
    if not path.get("planeDrops"):
        return set()
    ref=path["reference"]
    contacts=[(x,y,(h+d)/4) for n,x,y,h,d in pcb["drills"] if n==ref]
    for p in pcb["planes"]:
        if p["layer"]!=2 or p["net"]!=ref or p["style"]!="solid":
            continue
        for region in p["regions"]:
            rings=[contour(c) for c in region]
            def copper(x,y):
                return rings and contains(rings[0],x,y) and not any(contains(r,x,y) for r in rings[1:])
            points={(x,y) for x,y,r in contacts if any(
                copper(x+cos(radians(t))*r,y+sin(radians(t))*r) for t in range(0,360,45))}
            if points and len(points)==len(contacts):
                return points
    raise ValueError("地过孔未全部接入同一个底层实心铜区")


def _terminal_opening(ring,net,a,b,pads):
    """Identify only the isolation opening of a terminating plated pad.

    A trace necessarily ends inside that pad's antipad. Never excuse a
    mid-span crossing, another net, a merged slot or an oversized clearance.
    The 16 mil envelope is the same as the centreline escape check.
    """
    for pad in pads:
        if pad["layer"]!=12 or pad["net"]!=net:
            continue
        x,y,w,h,_=pad_box(pad)
        if min(hypot(u-x,v-y) for u,v in (a,b))>min(w,h):
            continue
        if not contains(ring,x,y):
            continue
        if pad["shape"][0]=="RECT":
            fits=all(hypot(max(0,abs(u-x)-w),max(0,abs(v-y)-h))<=16 for u,v in ring)
        else:
            fits=all(hypot(u-x,v-y)<=min(w,h)+16 for u,v in ring)
        if fits:
            return True
    return False


def critical_corridors(path,pcb,areas):
    """Check full trace widths against the reopened plane contours and drill bores.

    Unlike the 5 mil centreline samples, segment distance detects narrow slots.
    The contour is a polyline approximation, not a field solution.
    """
    result={}
    for n,z,x,y,u,v,width in pcb["tracks"]:
        rule=path["rules"][n]
        if rule["class"] not in FAST and "impedanceOhm" not in rule:
            continue
        entry=result.setdefault(n,dict(segments=0,violations=0,minimumMarginMil=None))
        entry["segments"]+=1
        a,b=(x,y),(u,v)
        margin=-width/2
        if z==1:
            for rings in areas:
                checked=[rings[0]]
                for ring in rings[1:]:
                    if _terminal_opening(ring,n,a,b,pcb.get("padGeometry",())):
                        entry["terminalOpenings"]=entry.get("terminalOpenings",0)+1
                    else:
                        checked.append(ring)
                if not contains(rings[0],x,y) or any(contains(h,x,y) for h in checked[1:]):
                    continue
                edge=min(segment_dist(a,b,c,e) for ring in checked for c,e in zip(ring,ring[1:]+ring[:1]))
                for _,px,py,hole,_ in pcb.get("drills",[]):
                    edge=min(edge,point_dist((px,py),a,b)-hole/2)
                margin=max(margin,edge-width/2)
        if margin<=0:
            entry["violations"]+=1
        current=entry["minimumMarginMil"]
        entry["minimumMarginMil"]=round(margin if current is None else min(margin,current),3)
    return result


def enforce_reference(path,pcb,ref):
    if not path.get("referenceOnly"):
        return
    planes=[p for p in pcb["planes"] if p["layer"]==2]
    if (len(planes)!=1 or planes[0]["net"]!=path["reference"] or
            ref.get("regions")!=1 or ref.get("status") in ("unknown","missing")):
        raise ValueError("底层参考地必须为一个已回读的实心连通铜区")
    if ref["bottomSignals"] or ref["uncovered"]:
        raise ValueError("检测到底层信号或顶层信号下方的参考地缺口")
    for net,stats in ref["criticalCorridors"].items():
        if stats["violations"]:
            raise ValueError(net+" 的高速回流通道内有缺口或钻孔")


def reference_check(path,pcb,pads):
    ref=path["reference"]
    if not ref:
        return dict(status="missing",reason="没有已验证的底层地铜")
    regions=[q for p in pcb["planes"] if p["layer"]==2 and p["net"]==ref and p["style"]=="solid"
             for q in p["regions"]]
    if not regions:
        raise ValueError("重新打开后找不到预期的底层实心地铜")
    try:
        areas=[[contour(c) for c in q] for q in regions]
        W,H=path["bounds"]
        if any(not (0<=x<=W and 0<=y<=H) for rings in areas for ring in rings for x,y in ring):
            raise ValueError("铜区坐标单位异常")
    except (ArithmeticError,TypeError,IndexError,ValueError):
        return dict(status="unknown",reason="底层铜区轮廓无法可靠解析，需人工复核")
    holes=[(p["net"],*pad_box(p)[:4],p["shape"][0]) for p in pads if p["layer"]==12]
    samples=escapes=0
    missing={}
    bottom=set()
    for n,z,x,y,u,v,width in pcb["tracks"]:
        if path["rules"][n]["class"] in ("power","ground"):
            continue
        if z!=1:
            bottom.add(n)
            continue
        steps=ceil(hypot(x-u,y-v)/5)
        for i in range(steps):
            t=(i+.5)/steps
            a,b=x+t*(u-x),y+t*(v-y)
            if any(net==n and (hypot(max(0,abs(a-px)-w),max(0,abs(b-py)-h))<=16
                   if kind=="RECT" else hypot(a-px,b-py)<=max(w,h)+16)
                   for net,px,py,w,h,kind in holes):
                escapes+=1
                continue
            samples+=1
            if not any(contains(rings[0],a,b) and not any(contains(r,a,b) for r in rings[1:]) for rings in areas):
                missing[n]=missing.get(n,0)+1
    corridors=critical_corridors(path,pcb,areas)
    risk=any(item["violations"] for item in corridors.values())
    return dict(status="review" if missing or bottom or not samples or len(areas)!=1 or risk else "screened",
                criticalCorridors=corridors,referenceOnly=path.get("referenceOnly",False),
                samples=samples,excludedPadEscapes=escapes,uncovered=missing,regions=len(areas),bottomSignals=sorted(bottom),pitchMil=5)


def parallel_risks(path,pcb):
    """Flag long parallel neighbours. Not a field or coupling calculation."""
    concerns=[]
    pairs={frozenset(g["nets"]) for g in path["groups"] if g["mode"]=="pair"}
    for left,right in combinations(pcb["tracks"],2):
        n,z,x,y,u,v,w=left
        m,k,a,b,c,d,t=right
        if n==m or z!=k or frozenset((n,m)) in pairs:
            continue
        if any(path["rules"][name]["class"] in {"power","ground"} for name in (n,m)):
            continue
        dx,dy=u-x,v-y
        if dx*(d-b)!=dy*(c-a):
            continue
        length=hypot(dx,dy)
        lo,hi=sorted(((dx*(a-x)+dy*(b-y))/length,(dx*(c-x)+dy*(d-y))/length))
        span=min(length,hi)-max(0,lo)
        gap=segment_dist((x,y),(u,v),(a,b),(c,d))-(w+t)/2
        if span>=150 and gap<3*max(w,t):
            concerns.append(dict(nets=[n,m],parallelMil=round(span,2),gapMil=round(gap,2)))
    return concerns


def silk_check(labels,pads):
    errors=[]
    rects=[]
    for p in pads:
        x,y,w,h,layers=pad_box(p)
        rects.append((x-w,y-h,x+w,y+h,p["ref"]+"."+p["pin"],layers))
    for name,x,y,size,rotation,align,layer in labels:
        if abs(rotation)>0.001 or align!=3:
            errors.append(name+" 位号旋转或对齐方式待复核")
            continue
        copper_layer=layer-2
        width=len(name)*size*.875+6
        for a,b,c,d,key,layers in rects:
            if copper_layer in layers and x<c+6 and x+width>a-6 and y>b-6 and y-size-8<d+6:
                errors.append(name+" 丝印靠近 "+key)
        rects.append((x,y-size-8,x+width,y,name,(copper_layer,)))
    absent=sorted({p["ref"] for p in pads}-{r[0] for r in labels})
    if absent:
        errors.append("缺少可见位号 "+", ".join(absent))
    return dict(checked=len(labels),issues=errors)


def screen(path,pcb,pads):
    ref=reference_check(path,pcb,pads)
    risks=parallel_risks(path,pcb)
    silk=silk_check(pcb["silk"],pads)
    warnings=list(path["audit"]["warnings"])+silk["issues"]
    if ref["status"]!="screened":
        warnings.append("需核对底层参考铜和返回路径")
    if risks:
        warnings.append("存在长距离近邻平行线，需核查串扰")
    critical=[n for n,r in path["rules"].items() if r["class"] in FAST or "impedanceOhm" in r]
    if critical:
        warnings.append("高速或敏感网须结合叠层和器件模型复核")
    power=[n for n,r in path["rules"].items() if r["class"] in ("power","ground")]
    quality=trace_quality(path,pcb["tracks"])
    require_spacing(path,quality)
    if quality["pitchExceptions"]:
        warnings.append(f'同层信号有 {len(quality["pitchExceptions"])} 对平行段未满足 {path.get("threeW",3)}W 中心距')
    if quality["layerParallel"] or quality["obliqueCrossings"]:
        warnings.append(f'跨层近邻平行段 {len(quality["layerParallel"])} 对，非正交交点 {len(quality["obliqueCrossings"])} 处')
    return dict(routing=quality,reference=ref,silkscreen=silk,parallelRisks=risks,critical=critical,rails=power,
                unbudgeted=[n for n in power if "maxDropMv" not in path["rules"][n]],
                warnings=warnings,productionApproved=False,
                limits=["SI 仅筛查长度、换层和邻线，阻抗及眼图待板厂叠层和器件模型验证",
                        "PI 按给定载流表和可选直流压降预算检查，温升和瞬态压降待验证",
                        "EMC 仅检查地铜投影和换层风险，辐射、传导及安全绝缘待专项复核"])
