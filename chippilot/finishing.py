"""Bounded, grid-exact local improvement of ordinary top-side paths."""
from math import hypot
from .copper import audit, point_dist, segment_dist
from .junctions import bevels, nodes, _spans
from .routing_policy import trace_quality, require_spacing, penalty
from .route_rules import FAST


def short_spans(lines):
    # CAD splits at taps. Count physical straight runs, not editor objects.
    return sum(length*hypot(dx,dy)<15 for _,_,(_,_,dx,dy,length,_) in _spans(lines))


def alternatives(a, b, step):
    """Both octile paths and centered doglegs with either one or two diagonals."""
    dx,dy=b[0]-a[0],b[1]-a[1]
    if not dx or not dy or abs(dx)==abs(dy):
        if a!=b:
            yield [a,b]
        return
    d=min(abs(dx),abs(dy))
    diagonal=(d if dx>0 else -d,d if dy>0 else -d)
    straight=(dx-diagonal[0],dy-diagonal[1])
    for first,second in ((diagonal,straight),(straight,diagonal)):
        yield [a,(a[0]+first[0],a[1]+first[1]),b]
        length=max(map(abs,first))
        for k in sorted({length//(2*step)*step,step*3,length-step*3}):
            if 0<k<length:
                mid=(a[0]+first[0]*k//length,a[1]+first[1]*k//length)
                yield [a,mid,(mid[0]+second[0],mid[1]+second[1]),b]


def simplify(points):
    result=[]
    for p in points:
        if len(result)>1:
            (a,b),(c,d)=result[-2:]
            dx,dy=p[0]-c,p[1]-d
            if dx*(c-a)+dy*(d-b)<=0:
                return None
            if dx*(d-b)==dy*(c-a):
                result.pop()
        result.append(p)
    return result


def cost(points):
    lengths=[hypot(x-u,y-v) for (x,y),(u,v) in zip(points,points[1:])]
    return len(lengths),sum(v<15 for v in lengths),round(sum(lengths),6)


def proposals(points,step):
    before=cost(points)
    options={}
    for i in range(len(points)-2):
        for j in range(i+2,min(i+11,len(points))):
            for mid in alternatives(points[i],points[j],step):
                new=simplify(points[:i]+mid+points[j+1:])
                if not new or len(new)>len(points):
                    continue
                after=cost(new)
                if after<before and all(a<=b for a,b in zip(after,before)):
                    options[tuple(new)]=after
    return sorted(options,key=options.get)


def cells(a,b,step):
    count=max(abs(a[0]-b[0]),abs(a[1]-b[1]))//step
    for i in range(count+1):
        yield ((a[0]+(b[0]-a[0])*i//count)//step,(a[1]+(b[1]-a[1])*i//count)//step,1)


def forks(lines):
    return {k:set(arms) for k,arms in nodes(lines) if len(arms)>2}


def contacts(lines,rest):
    return {i for i,l in enumerate(rest) if any(
        segment_dist(l[2:4],l[4:6],m[2:4],m[4:6])<=(l[6]+m[6])/2 for m in lines)}


def polish(plan,pads,mask,*,targets=None):
    """Never move a critical net, via, bypass, guide, branch root or matched group."""
    from .signoff import parallel_risks
    lines=plan["lines"]
    paths=[dict(p) for p in plan["paths"]]
    locked={n for group in plan["groups"] for n in group["nets"]}
    locked.update(v[0] for v in plan["vias"])
    locked.update(l[0] for l in lines if l[1]!=1)
    initial=forks(lines)
    risk=len(parallel_risks(plan,{"tracks":lines}))
    quality=penalty(trace_quality(plan,lines))
    edits=[]
    for index,path in enumerate(paths):
        n,width=path["net"],path["width"]
        rule=plan["rules"][n]
        if targets is not None and (n not in targets or rule["class"]=="power"):
            continue
        if (n in locked or path["role"] not in ("branch","trunk") or
                rule["class"] in FAST or rule["class"]=="ground" or "impedanceOhm" in rule):
            continue
        for _ in range(6):
            i=path["first"]
            j=i+path["count"]
            old=lines[i:j]
            if len(old)<2 or len(old)>100:
                break
            points=[tuple(l[2:4]) for l in old]+[tuple(old[-1][4:6])]
            if targets is None:
                options=proposals(points,plan["step"])
            else:
                from .tidy import variations
                options=variations(points,plan["step"],targets[n])
            if not options:
                break
            guides=rule.get("through",[]) if path["role"]=="trunk" else []
            blocked=mask(n,width)
            rest=[l for l in lines[:i]+lines[j:] if l[0]==n]
            touched=contacts(old,rest)
            for pts in options:
                edges=list(zip(pts,pts[1:]))
                if any(all(point_dist(p,a,b)>1e-6 for a,b in edges) for p in guides):
                    continue
                if any(p in blocked for a,b in edges for p in cells(a,b,plan["step"])):
                    continue
                changed=[[n,1,*a,*b,width] for a,b in edges]
                if targets is not None:
                    from .tidy import clears
                    if not clears(changed,old,plan,lines):
                        continue
                if contacts(changed,rest)!=touched:
                    continue
                updated=lines[:i]+changed+lines[j:]
                if forks(updated)!=initial:
                    continue
                try:
                    fills=bevels(updated,plan["junctionBevel"])
                    trial=dict(plan,lines=updated,bevels=fills,teardrops=[])
                    q=trace_quality(trial,updated)
                    require_spacing(trial,q)
                    if penalty(q)>quality:
                        continue
                    risks=len(parallel_risks(trial,{"tracks":updated}))
                    if risks>risk:
                        continue
                    audit(trial,pads,planning=True)
                except ValueError:
                    continue
                edits.append(dict(net=n,before=cost(points),after=cost(pts)))
                lines,quality,risk=updated,penalty(q),risks
                path["count"]=len(changed)
                for later in paths[index+1:]:
                    later["first"]+=len(changed)-len(old)
                break
            else:
                break
    return dict(plan,paths=paths,lines=lines,bevels=bevels(lines,plan["junctionBevel"]),
                finishing=dict(edits=edits,before=short_spans(plan["lines"]),after=short_spans(lines)))

