"""Redistribute straight runs on the routing grid. Endpoints stay fixed."""
from math import hypot
from .finishing import simplify,cost,proposals,polish
from .copper import segment_dist


def style(pts):
    lengths=[hypot(x-u,y-v) for (x,y),(u,v) in zip(pts,pts[1:])]
    return round(sum(max(0,40-d)**2 for d in lengths),3)


def direction(a,b):
    x,y=b[0]-a[0],b[1]-a[1]
    d=max(abs(x),abs(y))
    return x//d,y//d,d


def variations(pts,step,mode):
    # Slide an entire straight run with its two 45-degree corners. Solve the
    # displacement of adjacent runs exactly on the grid, including collapse.
    before=cost(pts)
    result={}
    def add(raw):
        v=simplify(raw)
        if not v or len(v)>len(pts) or len(set(v))!=len(v):
            return
        score=cost(v)
        if any(a>b for a,b in zip(score,before)):
            return
        fine=style(v)
        if score==before and fine>=old_style:
            return
        result[tuple(v)]=((*score,fine) if mode!="short" else (score[2],*score[:2],fine))
    old_style=style(pts)
    for v in proposals(pts,step):
        add(v)
    for i in range(len(pts)-3):
        a,b,c,d=pts[i:i+4]
        dx,dy,r=direction(a,b)
        ex,ey,t=direction(c,d)
        u,v,l=direction(b,c)
        det=ex*v-ey*u
        if not det:
            continue
        for k in range(-min(r,step*60),step*61,step):
            if not k:
                continue
            h=k*(dx*v-dy*u)//det
            if h>t or (dx*k-ex*h)*v!=(dy*k-ey*h)*u:
                continue
            m=(b[0]+dx*k,b[1]+dy*k)
            n=(c[0]+ex*h,c[1]+ey*h)
            if (n[0]-m[0])*u+(n[1]-m[1])*v<0:
                continue
            add(pts[:i+1]+([m] if m!=a else [])+([n] if n!=m and n!=d else [])+pts[i+3:])
    return sorted(result,key=result.get)


def clears(changed,old,plan,lines):
    n=old[0][0]
    rule=plan["rules"][n]
    for seg in changed:
        if seg in old:
            continue
        _,_,x,y,u,v,w=seg
        for m,z,a,b,c,d,t in lines:
            if n==m or z!=1:
                continue
            gap=max(rule["gap"],plan["rules"][m]["gap"])+(w+t)/2
            if max(min(x,u)-max(a,c),min(a,c)-max(x,u),min(y,v)-max(b,d),min(b,d)-max(y,v))>=gap:
                continue
            if segment_dist((x,y),(u,v),(a,b),(c,d))+1e-6<gap:
                return False
    return True


def refine(router,plan,focus):
    # Use fixed pad/antipad masks; the exact final track/via/pad checks are
    # independent of these masks. No paths, net rules or anchors are unlocked.
    router.rasters={}
    router.obstacles=list(router.fixed)
    router.start_index=len(router.fixed)
    router.lane_reservations=[]
    router.clock_shadow=set()
    router.clock_via=set()
    router.protected={}
    masks={}
    def mask(n,w):
        if (n,w) not in masks:
            masks[n,w]=router.masks(n,w)[0]
        return masks[n,w]
    result=polish(plan,router.pads,mask,targets=focus)
    if result["lines"]==plan["lines"]:
        return None
    return router.validate(result)
