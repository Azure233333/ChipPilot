"""Independent geometric and netlist checks for routed copper."""
from collections import defaultdict
from math import hypot
from .teardrops import canonical as canonical_drops
from .junctions import bevels, canonical, corner_stats

def copper_coverage(lines):
    """Canonical intervals ignore splitting or joining at pads and branch points."""
    spans = defaultdict(list)
    for net, layer, x1, y1, x2, y2, width in lines:
        if not net or layer not in (1, 2) or not width:
            raise ValueError("走线回读缺少网络、铜层或线宽")
        dx, dy = x2 - x1, y2 - y1
        if not dx and not dy:
            raise ValueError("走线长度为零")
        if dx and dy and abs(dx) != abs(dy):
            raise ValueError("走线角度与网格规划不符")
        if dx:
            slope = dy / dx
            key = net, layer, width, slope, y1 - slope * x1
            limits = sorted((x1, x2))
        else:
            key = net, layer, width, "vertical", x1
            limits = sorted((y1, y2))
        spans[key].append(limits)
    covered = {}
    for key, ranges in spans.items():
        merged = []
        for lo, hi in sorted(ranges):
            if merged and lo <= merged[-1][1]:
                merged[-1][1] = max(hi, merged[-1][1])
            else:
                merged.append([lo, hi])
        covered[key] = merged
    return covered


def verify_geometry(plan, pcb):
    if copper_coverage(plan["lines"]) != copper_coverage(pcb["tracks"]):
        raise ValueError("重新打开后铜线的网络、层、线宽或路径与规划不符")
    if canonical(plan.get("bevels",[])) != canonical(pcb.get("bevels",[])):
        raise ValueError("重新打开后分支倒角的网络、铜层或轮廓与规划不符")
    if canonical_drops(plan.get("teardrops",[]))!=canonical_drops(pcb.get("teardrops",[])):
        raise ValueError("重新打开后泪滴铜区的网络、铜层或轮廓与规划不符")
    if sorted(plan["vias"]) != sorted(pcb["drills"]):
        raise ValueError("重新打开后过孔的网络、位置或孔径与规划不符")



def pad_box(p):
    shape,layer=p["shape"],p["layer"]
    if shape[0] not in ("RECT","ELLIPSE","OVAL") or layer not in (1,2,12):
        raise ValueError(f"暂不支持的焊盘 {p['ref']}.{p['pin']}")
    w,h=shape[1]/2,shape[2]/2
    turns=round(p["rotation"]/90)
    if abs(turns*90-p["rotation"])>1e-6:
        raise ValueError("非正交焊盘需要人工复核")
    if turns%2:
        w,h=h,w
    return p["x"],p["y"],w,h,(1,2) if layer==12 else (layer,)


def point_dist(p,a,b):
    x,y=p
    dx,dy=b[0]-a[0],b[1]-a[1]
    t=((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy or 1)
    t=max(0,min(t,1))
    return hypot(x-a[0]-t*dx,y-a[1]-t*dy)


def segment_dist(a,b,c,d):
    def cross(p,q,r):
        return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    if cross(a,b,c)*cross(a,b,d)<0 and cross(c,d,a)*cross(c,d,b)<0:
        return 0
    return min(point_dist(a,c,d),point_dist(b,c,d),point_dist(c,a,b),point_dist(d,a,b))


def rect(x,y,w,h):
    return [(x-w,y-h),(x+w,y-h),(x+w,y+h),(x-w,y+h)]


def distance(a,b):
    # A shape is a centre segment plus radius, or a conservative pad rectangle.
    def inside(p,shape):
        if len(shape)>4:
            x,y=p
            hit=False
            for (a,b),(u,v) in zip(shape,shape[1:]+shape[:1]):
                if (b>y)!=(v>y) and x<a+(u-a)*(y-b)/(v-b):
                    hit=not hit
            return hit
        if len(shape)==3:
            sides=[(b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
                   for a,b in zip(shape,shape[1:]+shape[:1])]
            return min(sides)>=0 or max(sides)<=0
        return (len(shape)==4 and shape[0][0]<=p[0]<=shape[2][0] and shape[0][1]<=p[1]<=shape[2][1])
    if inside(a[0],b) or inside(b[0],a):
        return 0
    aa=a+[a[0]] if len(a)>2 else a
    bb=b+[b[0]] if len(b)>2 else b
    return min(segment_dist(p,q,r,s) for p,q in zip(aa,aa[1:]) for r,s in zip(bb,bb[1:]))


def audit(plan,pads,*,planning=False,plane_contacts=None):
    """Reconstruct connectivity from individual copper objects, without trusting net labels."""
    rules=plan["rules"]
    if plan.get("referenceOnly"):
        if not plan.get("reference"):
            raise ValueError("未配置底层参考地")
        if any(item[1]!=1 for key in ("lines","bevels","teardrops") for item in plan.get(key,[])):
            raise ValueError("底层留给参考地，禁止布线或附加铜区")
        if any(v[0]!=plan["reference"] for v in plan["vias"]):
            raise ValueError("底层留给参考地，禁止非地过孔")
    W,H=plan["bounds"]
    objects=[]
    def add(n,layers,shape,r,kind):
        xs,ys=zip(*shape)
        bounds=(min(xs)-r,min(ys)-r,max(xs)+r,max(ys)+r)
        if min(bounds[0],bounds[1],W-bounds[2],H-bounds[3])<plan["edge"]-1e-5:
            raise ValueError(f"{n} {kind} 越过板边净空")
        objects.append((n,set(layers),shape,r,bounds,kind))
    for p in pads:
        x,y,w,h,layers=pad_box(p)
        n=p["net"] or ""
        if p["shape"][0]=="OVAL" or (p["shape"][0]=="ELLIPSE" and w==h):
            r=min(w,h)
            add(n,layers,[(x-w+r,y-h+r),(x+w-r,y+h-r)],r,"pad")
        else:
            add(n,layers,rect(x,y,w,h),0,"pad")
    stats={n:dict(length=0,lower=0,vias=0,tracks=0) for n in rules}
    for n,z,x,y,u,v,width in plan["lines"]:
        if width not in (rules[n]["width"],rules[n]["branch"]):
            raise ValueError(n+" 线宽错误")
        length=hypot(u-x,v-y)
        stats[n]["length"]+=length
        stats[n]["tracks"]+=1
        if z==2:
            stats[n]["lower"]+=length
        add(n,(z,),[(x,y),(u,v)],width/2,"track")
    for n,x,y,hole,diameter in plan["vias"]:
        if diameter-hole<10 or hole<8:
            raise ValueError(n+" 过孔环宽或孔径不足")
        stats[n]["vias"]+=1
        add(n,(1,2),[(x,y),(x,y)],diameter/2,"via")
    fills=plan.get("bevels",[])
    for net,layer,polygon in fills:
        # Solid fill outline width is 0.2 mil in the editor.
        add(net,(layer,),[tuple(pt) for pt in polygon],0.1,"bevel")
    for net,layer,polygon in plan.get("teardrops",[]):
        add(net,(layer,),[tuple(p) for p in polygon],.1,"teardrop")
    roots=list(range(len(objects)))
    def find(i):
        while roots[i]!=i:
            roots[i]=roots[roots[i]]
            i=roots[i]
        return i
    tolerance=1e-5
    min_gap=float("inf")
    order=sorted(range(len(objects)),key=lambda i:objects[i][4][0])
    margin=max(r["gap"] for r in rules.values())
    for idx,i in enumerate(order):
        n,z,shape,r,box,kind=objects[i]
        for a,b,c,d in plan["keepouts"]:
            if distance(shape,[(a,b),(c,b),(c,d),(a,d)])-r<rules.get(n,{}).get("gap",plan["clearance"])-tolerance:
                raise ValueError((n or "NC")+" 侵入禁布区净空")
        for j in order[idx+1:]:
            other,oz,oshape,orr,obox,okind=objects[j]
            if obox[0]>box[2]+margin:
                break
            if not z&oz or max(box[1]-obox[3],obox[1]-box[3])>margin:
                continue
            gap=distance(shape,oshape)-r-orr
            if n and n==other:
                if gap<=tolerance:
                    if "via" in (kind,okind) and {kind,okind}<={"pad","via"}:
                        raise ValueError(n+" 过孔与焊盘或过孔重叠")
                    roots[find(i)]=find(j)
                continue
            limit=max(rules.get(k,{}).get("gap",plan["clearance"]) for k in (n,other))
            min_gap=min(min_gap,gap)
            if gap<limit-tolerance:
                raise ValueError(f"{n or 'NC'} / {other or 'NC'} 实际间距 {gap:.2f} mil 低于 {limit} mil")
    if plan.get("planeDrops"):
        ref=plan["reference"]
        via_ids=[i for i,(n,_,_,_,_,k) in enumerate(objects) if k=="via" and n==ref]
        if not via_ids:
            raise ValueError("缺少地过孔")
        for i in via_ids:
            if not planning and (not plane_contacts or objects[i][2][0] not in plane_contacts):
                raise ValueError("地过孔未核实连接同一实心地铜")
            roots[find(i)]=find(via_ids[0])
    components=defaultdict(set)
    for i,(n,*_) in enumerate(objects):
        if n:
            components[n].add(find(i))
    broken=[n for n in components if len(components[n])!=1]
    if broken:
        raise ValueError("铜线拓扑存在开路或孤立线段 "+", ".join(broken))
    required=bevels(plan["lines"],plan.get("junctionBevel",8))
    if canonical(fills)!=canonical(required):
        raise ValueError("存在未倒角或错误的分支接点")
    for n,r in rules.items():
        if "maxDropMv" in r:
            squares=sum(hypot(x-u,y-v)/w for net,z,x,y,u,v,w in plan["lines"] if net==n)
            drop=(squares*r["sheetMilliOhm"]+stats[n]["vias"]*r["viaMilliOhm"])*r["currentA"]
            stats[n]["dropEstimateMv"]=round(drop,4)
            if drop>r["maxDropMv"]:
                raise ValueError(n+" 铜线和过孔保守直流压降估算超限")
        if stats[n]["length"]>r.get("maxLength",float("inf"))+tolerance:
            raise ValueError(n+" 超出长度限制")
        if stats[n]["vias"]>r.get("maxVias",float("inf")):
            raise ValueError(n+" 超出过孔预算")
    matched=[]
    for group in plan["groups"]:
        ns=group["nets"]
        if any(sum(p["net"]==n for p in pads)!=2 for n in ns):
            raise ValueError("等长仅适用于点对点网络")
        lengths=[stats[n]["length"] for n in ns]
        skew=max(lengths)-min(lengths)
        if skew>group["maxSkew"]+tolerance:
            raise ValueError("线组长度差超限 "+", ".join(ns))
        match=dict(nets=ns,skew=round(skew,3))
        if group["mode"]=="fanout":
            # Reconstruct from actual pad rows. CAD can split lines, hence
            # compare physical intervals rather than editor object counts.
            from .fanout import centered_lanes
            step=plan["step"]
            ports=defaultdict(list)
            for p in pads:
                if p["net"] in ns:
                    x,y,_,_,layers=pad_box(p)
                    ports[p["net"]].append([(round(x/step),round(y/step),z) for z in layers])
            ideal=[]
            for n,lane in zip(ns,centered_lanes(group,ports,step)):
                ideal.extend([n,1,a*step,b*step,c*step,d*step,rules[n]["width"]]
                             for (a,b,_),(c,d,_) in zip(lane,lane[1:]))
            if copper_coverage(ideal)!=copper_coverage(l for l in plan["lines"] if l[0] in ns):
                raise ValueError("扇出走线偏离对称中心或节距")
            match.update(mode="fanout",pitch=group["pitch"],endPitch=group["endPitch"])
        matched.append(match)
    length=sum(s["length"] for s in stats.values())
    bottom=sum(s["lower"] for n,s in stats.items() if rules[n]["class"]!="ground")
    warnings=[]
    from .route_rules import FAST
    for n,s in stats.items():
        if not s["tracks"]:
            warnings.append(n+" 只有一个连接点")
        if rules[n]["class"] in FAST:
            if not plan["reference"] or s["lower"] or s["vias"]:
                warnings.append(n+" 需要核查参考层与换层回流")
        for k in ("length","lower"):
            s[k]=round(s[k],3)
    corners=corner_stats(plan["lines"])
    corners["beveledSectors"]=len(fills)
    corners["unbeveledSectors"]=corners["junctionRight"]-len(fills)
    from .finishing import short_spans
    short=short_spans(plan["lines"])
    score=12*short+15*corners["turns45"]+length+300*len(plan["vias"])+21*len(plan["lines"])+2*bottom+5000*len(warnings)
    return dict(shortSpans=short,teardrops=len(plan.get("teardrops",[])),length=round(length,2),nonGroundBottom=round(bottom,2),score=round(score,2),
                topology="pendingPlane" if planning and plan.get("planeDrops") else "connected",netCount=len(components),stats=stats,warnings=warnings,
                matches=matched,corners=corners,spacing="passed",angle="45-degree turns; beveled junctions",
                minimumClearanceLowerBoundMil=round(min(margin,min_gap),4))
