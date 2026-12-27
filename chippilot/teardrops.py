"""Locally generated tapered copper at pad and via entries (mil)."""
from collections import defaultdict
from math import hypot
from .junctions import _spans


def canonical(rows):
    # Preserve polygon edge order. A renderer can rotate or reverse the list.
    items=[]
    for n,z,points in rows:
        if len(points)!=6 or z not in (1,2) or not n:
            raise ValueError("泪滴铜区回读格式错误")
        seq=[(round(x,4),round(y,4)) for x,y in points]
        items.append((n,z,min(tuple(p[i:]+p[:i]) for p in (seq,seq[::-1]) for i in range(6))))
    return sorted(items)


def generate(plan,pads):
    from .copper import distance, rect, pad_box
    rules=plan["rules"]
    anchors=defaultdict(list)
    obstacles=[]
    skips=defaultdict(int)
    fills=[]
    records=[]
    W,H=plan["bounds"]
    def obstacle(n,layers,shape,radius):
        xs,ys=zip(*shape)
        box=(min(xs)-radius,min(ys)-radius,max(xs)+radius,max(ys)+radius)
        obstacles.append((n,layers,shape,radius,box))
    for p in pads:
        x,y,w,h,layers=pad_box(p)
        n=p["net"]
        obstacle(n,layers,rect(x,y,w,h),0)
        for z in layers:
            anchors[n,z].append((x,y,w,h,p["ref"]+"."+p["pin"],p["shape"][0]))
    for n,x,y,_,diameter in plan["vias"]:
        r=diameter/2
        for z in (1,2):
            anchors[n,z].append((x,y,r,r,"via","ELLIPSE"))
        obstacle(n,(1,2),[(x,y)]*2,r)
    for x,y,u,v in plan["keepouts"]:
        obstacle("",(1,2),[(x,y),(u,y),(u,v),(x,v)],0)
    for n,z,x,y,u,v,width in plan["lines"]:
        obstacle(n,(z,),[(x,y),(u,v)],width/2)
    for n,z,pts in plan["bevels"]:
        obstacle(n,(z,),pts,.1)
    margin=max(rule["gap"] for rule in rules.values())+.1
    def clear(n,z,points):
        xs,ys=zip(*points)
        a,b,c,d=min(xs),min(ys),max(xs),max(ys)
        if min(a,b,W-c,H-d)<plan["edge"]+.1:
            return False
        for other,layers,shape,radius,(l,t,u,v) in obstacles:
            if other==n or z not in layers or max(a-u,b-v,l-c,t-d)>margin:
                continue
            gap=max(rules[n]["gap"],rules[other]["gap"] if other else plan["clearance"])
            if distance(points,shape)<radius+gap+.1-1e-6:
                return False
        return True

    seen=set()
    for n,z,(x,y,dx,dy,steps,width) in _spans(plan["lines"]):
        norm=hypot(dx,dy)
        vx,vy=dx/norm,dy/norm
        for a,b,w,h,owner,kind in anchors[n,z]:
            along=(a-x)*vx+(b-y)*vy
            at=max(0,min(steps*norm,along))
            cx,cy=x+vx*at,y+vy*at
            if hypot(cx-a,cy-b)>min(plan["step"]*.76,min(w,h)*.6):
                continue
            def inside(px,py):
                if kind=="RECT":
                    return max(abs(px-a)/w,abs(py-b)/h)<=1
                if kind=="OVAL":
                    r=min(w,h)
                    return hypot(max(0,abs(px-a)-w+r),max(0,abs(py-b)-h+r))<=r
                return ((px-a)/w)**2+((py-b)/h)**2<=1
            for sign,run in ((1,steps*norm-at),(-1,at)):
                if run<=1:
                    continue
                ux,uy=vx*sign,vy*sign
                key=n,z,a,b,ux,uy
                if key in seen:
                    continue
                seen.add(key)
                if rules[n]["class"]=="pair" or "impedanceOhm" in rules[n]:
                    skips["controlledGeometry"]+=1
                    continue
                # The taper starts within the actual land and ends inside the trace.
                def point(t,r):
                    return [round(cx+ux*t-uy*r,2),round(cy+uy*t+ux*r,2)]
                lo,hi=0,2*hypot(w,h)
                for _ in range(12):
                    mid=(lo+hi)/2
                    if inside(*point(mid,0)):
                        lo=mid
                    else:
                        hi=mid
                neck=width/2
                length=min(2.5*width,1.8*min(w,h),run-lo-.5)
                if length<max(3,width*.45):
                    skips["short"]+=1
                    continue
                wide=min(min(w,h)*.85,neck*2.5)
                if wide<neck+1:
                    skips["narrow"]+=1
                    continue
                for scale in (1,.8,.6,.4):
                    base=neck+(wide-neck)*scale
                    start=max(0,lo-.45*min(w,h))
                    if base<neck+1 or not all(inside(*point(start,side*base)) for side in (-1,1)):
                        continue
                    end=lo+length*scale
                    shoulder=neck+(base-neck)*.3
                    middle=(start+end)/2
                    tip=neck-.25
                    polygon=[point(start,base),point(middle,shoulder),point(end,tip),
                             point(end,-tip),point(middle,-shoulder),point(start,-base)]
                    if clear(n,z,polygon):
                        fills.append([n,z,polygon])
                        obstacle(n,(z,),polygon,.1)
                        records.append(dict(net=n,layer=z,contact=owner,x=a,y=b))
                        break
                else:
                    skips["shapeOrClearance"]+=1
    return fills,dict(count=len(fills),viaEntries=sum(r["contact"]=="via" for r in records),
                      skipped=dict(skips),contacts=records)

