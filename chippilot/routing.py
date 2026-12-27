"""Constraint-driven two-layer routing. Coordinates are mil, +Y down."""
from __future__ import annotations

from collections import defaultdict
from heapq import heappop, heappush
from math import ceil, floor, hypot
from itertools import combinations

from .route_rules import FAST, load_rules, resolve
from .junctions import bevels
from .teardrops import generate as generate_drops
from .routing_policy import priorities, trace_quality, penalty, require_spacing
from .copper import verify_geometry, copper_coverage, audit, pad_box

WIDTH, GAP, VIA, HOLE = 7, 7, 26, 12
R1_LAYOUT = {
    "J1":[700,150],"U2":[700,490],"C1":[610,260],"C2":[610,370],
    "R1":[1390,210],"R2":[1390,350],"JP2":[1610,210],"JP3":[1610,350],
    "U3":[1910,330],"C3":[1940,450],"J2":[1510,890],"R3":[1810,1080],
    "JP1":[2070,890],
}
DIRECTIONS = ((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1),(0,0))


def layout(parts, expected=None, cfg=None, pads=None):
    cfg = cfg or load_rules()
    if (set(cfg["positions"]) | set(cfg.get("rotations",{}))) - set(parts):
        raise ValueError("布局表中存在未知位号")
    if (set(parts)==set(R1_LAYOUT) and "OLED-TH_L27.8" in parts["U2"]["footprint"]
            and parts["U3"]["footprint"].startswith("SENSOR-SMD")
            and all(parts[n]["footprint"]=="R0805" for n in ("R1","R2"))
            and all(parts[n]["footprint"]=="C0805" for n in ("C1","C2","C3"))):
        if expected and expected.get(("J1","2"))=="3V3" and expected.get(("U3","2"))=="3V3":
            supply=cfg["nets"].setdefault("3V3",{})
            if "root" not in supply:
                supply.update(root="J1.2",trunkEnd="U3.2")
        plan = dict(decoupling=cfg["decoupling"] or {"C1":"J1.2","C2":"U2.2","C3":"U3.2"},bounds=[2300,1600],positions=R1_LAYOUT.copy(),rotations={"C1":180,"C2":180,"C3":180,"R1":90,"R2":270},
                    silk={"C1":[445,260],"C2":[445,370],"C3":[1810,450],"J1":[500,90],
                          "U2":[160,420],"R1":[1355,115],"R2":[1355,495],"JP2":[1505,135],
                          "JP3":[1505,480],"U3":[1830,205],"J2":[1360,820],
                          "JP1":[1920,820],"R3":[1740,1015]} if not cfg["positions"] else {},
                    zones={"显示与供电":["J1","U2","C1","C2"], "总线上拉与隔离":["R1","R2","JP2","JP3"],
                           "传感与去耦":["U3","C3"],"回环测试":["J2","R3","JP1"]})
    else:
        if pads is None:
            raise ValueError("自动布局需要封装的相对焊盘坐标")
        from .placement import floorplan
        plan=floorplan(parts,expected,pads,cfg)
    plan["rotations"].update(cfg.get("rotations",{}))
    if set(plan["rotations"])-set(parts):
        raise ValueError("旋转规则含未知位号")
    if cfg.get("zones"):
        members={r for group in cfg["zones"].values() for r in group}
        if members!=set(parts):
            raise ValueError("功能分区需覆盖当前工程所有器件")
        plan["zones"]=cfg["zones"]
    if cfg["bounds"] is not None:
        plan["bounds"]=cfg["bounds"]
    plan["positions"].update(cfg["positions"])
    if any(not (0<x<plan["bounds"][0] and 0<y<plan["bounds"][1]) for x,y in plan["positions"].values()):
        raise ValueError("元件位置在所选板框之外，请检查布局规则")
    return plan


def _octile(a,b):
    dx,dy = abs(a[0]-b[0]),abs(a[1]-b[1])
    return 10*max(dx,dy)+4*min(dx,dy)


class Router:
    """A committed route is an obstacle for all other nets. Search is local only."""
    def __init__(self, pads, bounds, keepouts=(), cfg=None):
        self.cfg=cfg or load_rules()
        self.bias={}
        self.tie_rank={}
        self.step=5 if any(min(p["shape"][1:3])<18 for p in pads) else 10
        self.bounds=bounds
        self.pads=pads
        self.plane_only=self.cfg["referenceOnly"]
        self.nx,self.ny=(int(x/self.step) for x in bounds)
        if not pads or len(pads)>300 or self.nx*self.ny>3500000:
            raise ValueError("走线规模超出支持范围")
        self.rects=list(self.cfg["keepouts"])+[[x-r,y-r,x+r,y+r] for x,y,r in keepouts]
        self.holes=self.cfg.get("mountingHoles",[])
        for x,y,diam in self.holes:
            if min(x,y,bounds[0]-x,bounds[1]-y)<diam/2:
                raise ValueError("安装孔超出板框")
            guard=diam/2+self.cfg["holeClearance"]
            self.rects.append([x-guard,y-guard,x+guard,y+guard])
        self.escapes=defaultdict(set)
        self.points=defaultdict(list)
        self.fixed=[]
        self.locs=defaultdict(dict)
        for a,b,c,d in self.rects:
            self.fixed.append(((a+c)/2,(b+d)/2,(c-a)/2,(d-b)/2,(1,2),""))
        for p in pads:
            x,y,w,h,layers=pad_box(p)
            if min(x-w,y-h,bounds[0]-x-w,bounds[1]-y-h)<self.cfg["edge"]:
                raise ValueError("焊盘超出板框安全边距 "+p["ref"])
            n=p["net"] or ""
            self.fixed.append((x,y,w,h,layers,n))
            if not n:
                continue
            i,j=round(x/self.step),round(y/self.step)
            if abs(i*self.step-x)>w or abs(j*self.step-y)>h:
                raise ValueError("焊盘过小，请采用更细的网格")
            pt=tuple((i,j,z) for z in layers if not self.plane_only or z==1)
            if not pt:
                raise ValueError(n+" 底层焊盘无法从顶层直接引出")
            self.points[n].append(pt)
            # Use the long axis to launch signals from fine-pitch IC pads.
            if max(w,h)>2*min(w,h) and min(w,h)<=8:
                for offset in range(-ceil(max(w,h)/self.step),ceil(max(w,h)/self.step)+1):
                    for side in (-1,1):
                        for z in layers:
                            self.escapes[n].add((i+offset,j+side,z) if w>h else (i+side,j+offset,z))
            self.locs[n][p["ref"]+"."+p["pin"]]=pt
        self.rules=resolve(self.cfg,self.points)
        self.priority=priorities(pads,self.rules,self.cfg)
        self.pins={p["ref"]+"."+p["pin"]:p for p in pads}
        for n,r in self.rules.items():
            if "trunkEnd" in r and r["trunkEnd"] not in self.locs[n]:
                raise ValueError(n+" 主干终点未连接")
            if "root" in r and r["root"] not in self.locs[n]:
                raise ValueError(n+" 的主干起点未连接")
        ref=self.cfg["reference"]
        if ref=="auto":
            ref="GND" if "GND" in self.rules and not self.cfg["keepouts"] and not self.holes else None
        if ref is not None:
            if ref not in self.rules or self.rules[ref]["class"]!="ground" or self.cfg["keepouts"] or self.holes:
                raise ValueError("参考铜层须使用已连接的地网且无自定义禁布区或安装孔")
        if self.plane_only and not ref:
            raise ValueError("底层专用需要有效的参考地铜")
        self.ref=ref
        mode=self.cfg.get("groundMode","auto")
        if mode=="drops" and not self.ref:
            raise ValueError("局部接地需要实心参考地铜")
        self.drops=bool(self.ref and (mode=="drops" or
                        (mode=="auto" and len(self.points[self.ref])>=(6 if self.cfg.get("decoupling") else 10))))
        if self.drops and ("root" in self.rules[self.ref] or "maxDropMv" in self.rules[self.ref]):
            if mode=="drops":
                raise ValueError("地铜回流模式不支持指定地网树根或计算铜面压降，请改用 tree 模式")
            self.drops=False
        self.bypass=defaultdict(list)
        for cap,key in self.cfg.get("decoupling",{}).items():
            pairs=[(n,pin) for n,r in self.rules.items() if r["class"]=="power" and key in self.locs[n]
                   for pin in self.locs[n] if pin.split(".")[0]==cap]
            if len(pairs)!=1 or not any(r["class"]=="ground" and any(k.split(".")[0]==cap for k in self.locs[n])
                                        for n,r in self.rules.items()):
                raise ValueError("去耦电容与电源脚或地网不匹配 "+cap+" → "+key)
            n,pin=pairs[0]
            self.bypass[n].append((pin,key))
        self.groups={n:g for g in self.cfg["groups"] if g["mode"]!="match" for n in g["nets"]}

    def masks(self, n, width):
        """Inflate the obstacles for this net's own width and isolation class."""
        s=self.step
        clearance=self.rules[n]["gap"]
        # The previous net is a fixed obstacle for subsequent nets. Incrementally
        # rasterise it once per (trace width, clearance) instead of once per pin.
        key=width,clearance
        index,base,holes,halo=self.rasters.get(key,(len(self.fixed),set(),set(),set()))
        def stamp(objects,blocked,no_via,near):
            for x,y,w,h,layers,other in objects:
                gap=max(clearance,self.rules[other]["gap"] if other else self.cfg["gap"])
                # A foreign through-hole pad clears a larger aperture in the
                # reference plane than the nominal signal clearance on top.
                if (self.plane_only and other and other!=self.ref and len(layers)==2
                        and self.rules[n]["class"] not in ("ground","power")):
                    gap=max(gap,self.cfg["antipadClearance"])
                radius=gap+width/2
                vr=gap+self.cfg["via"]/2
                reach=max(vr,radius+s)
                for i in range(ceil((x-w-reach)/s),floor((x+w+reach)/s)+1):
                    dx=max(0,abs(i*s-x)-w)
                    for j in range(ceil((y-h-reach)/s),floor((y+h+reach)/s)+1):
                        dist=hypot(dx,max(0,abs(j*s-y)-h))
                        if dist<vr+0.8:
                            no_via.add((i,j))
                        if other!=n and dist<radius+s:
                            for z in layers:
                                if dist<radius+(1.3 if s==10 else 0.35):
                                    blocked.add((i,j,z))
                                else:
                                    near.add((i,j,z))
        stamp(self.obstacles[index:self.start_index],base,holes,halo)
        self.rasters[key]=(self.start_index,base,holes,halo)
        blocked,no_via,near=base.copy(),holes.copy(),halo.copy()
        stamp(self.fixed,blocked,no_via,near)
        stamp(self.lane_reservations,blocked,no_via,near)
        stamp(self.obstacles[self.start_index:],blocked,no_via,near)
        if self.rules[n]["class"]!="ground":
            # Keep the reference under clocks clear, even if a via is cheap.
            blocked.update(self.clock_shadow)
            no_via.update(self.clock_via)
        if n in self.protected:
            for sink,tap,path,local_width in self.protected[n]:
                a,b,w,h,layers=pad_box(self.pins[sink])
                u,v,_,_,_=pad_box(self.pins[tap])
                # Keep the distribution tree off the load pin and its local spur.
                # Only the capacitor landing is a legal connection to this spur.
                for i,j,z in path:
                    if hypot(i*s-u,j*s-v)<=30:
                        continue
                    r=ceil((width+local_width+2)/(2*s))
                    for x0 in range(i-r,i+r+1):
                        for y0 in range(j-r,j+r+1):
                            if (x0-i)**2+(y0-j)**2<=r*r and hypot(x0*s-u,y0*s-v)>15:
                                blocked.add((x0,y0,z))
                                no_via.add((x0,y0))
                stamp([(a,b,w,h,layers,"")],blocked,no_via,near)
        margin=ceil((self.cfg["edge"]+width/2)/s)
        return blocked,no_via,near,margin

    def path(self,n,start,goal,width,via_left,incoming=None):
        s=self.step
        if self.plane_only:
            via_left=False
        blocked,no_via,near,m=self.masks(n,width)
        vm=ceil((self.cfg["edge"]+self.cfg["via"]/2)/s)
        kind=self.rules[n]["class"]
        ground=kind=="ground"
        critical=kind in FAST
        goal=set(goal)
        target=min(goal) if len(goal)<=2 else min(sorted(goal),key=lambda q:_octile(q,min(start)))
        cost,prev,queue={},{},[]
        distance,turn,via,bottom,quiet=self.bias.get(n,(0,0,0,0,0))
        penalty_top=self.cfg["topPenalty"]+bottom
        cross_cost=self.cfg["orthogonalPenalty"]+quiet
        if not goal-blocked or not (set(start)-blocked):
            raise ValueError(n+" 端点周围净空不足")
        arms=self.arms[n]
        def safe_join(point,dx,dy):
            # Ray directions point out of the junction. Elbows must be obtuse.
            # A tee may attach perpendicularly, but never in an acute fork.
            rays=arms.get(point)
            if not rays:
                return True
            limit=0 if len(rays)==1 else 1
            for a,b in rays:
                dot=a*dx+b*dy
                if dot>=limit:
                    return False
                if dot==0:
                    # Reserve copper beyond each side of the corner so even
                    # the shortest arm can accommodate the bevel.
                    for i in range(1,ceil((width/2+.8)/(s*hypot(a,b)))):
                        if (a,b) not in arms.get((point[0]+i*a,point[1]+i*b,point[2]),()):
                            return False
            return True
        # Source and sink may be on either side of a plated pin.
        weight=1.02 if self.trial%3==0 else 1.18
        if self.trial%3==2:
            weight=1.45
        for p in sorted(start):
            if p not in blocked and m<=p[0]<=self.nx-m and m<=p[1]<=self.ny-m:
                cost[p]=0
                heappush(queue,(_octile(p,target),0,p))
        # An unbiased search on the coarse grid is particularly useful for
        # sparse boards. Keep it in the candidate pool for comparison.
        plain=self.trial==0 and self.step==10
        if plain:
            weight=1
        directions=DIRECTIONS if self.trial%2==0 else tuple(reversed(DIRECTIONS))
        while queue:
            _,g,p=heappop(queue)
            if cost[p]!=g:
                continue
            if p in goal:
                out=[p]
                while out[-1] in prev:
                    out.append(prev[out[-1]])
                return out[::-1]
            self.budget-=1
            if self.budget<0:
                raise ValueError("寻路达到计算上限，请简化布局")
            x,y,z=p
            last=prev.get(p,p)
            vx,vy=x-last[0],y-last[1]
            if incoming and p not in prev:
                vx,vy=incoming
            at_join=p not in prev and p in arms
            if at_join and len(arms[p])==1:
                a,b=next(iter(arms[p]))
                vx,vy=-a,-b
            # The new leg also needs enough length for its inside bevel.
            # Test the straight run back to the trunk before allowing a bend.
            departing=False
            if p in prev and (vx or vy) and arms:
                required=max(self.rules[n]["width"],self.rules[n]["branch"])/2+.8
                origin=p
                for i in range(1,ceil(required/(s*hypot(vx,vy)))):
                    origin=prev.get(origin)
                    if origin!=(x-i*vx,y-i*vy,z):
                        break
                    if origin in arms and any(a*vx+b*vy==0 for a,b in arms[origin]):
                        departing=True
                        break
            for dx,dy in directions:
                if departing and (dx,dy)!=(vx,vy):
                    continue
                flip=not(dx or dy)
                q=(x+dx,y+dy,3-z if flip else z)
                if not(m<=q[0]<=self.nx-m and m<=q[1]<=self.ny-m) or q in blocked:
                    continue
                if flip:
                    if (not via_left or (x,y) in no_via or
                            min(x,y,self.nx-x,self.ny-y)<vm):
                        continue
                    ng=g+via+(2500 if plain else 2200+450*(self.trial%4))//s
                    if not plain and (x,y) in self.return_penalty:
                        ng+=60
                    if x%(20//s) or y%(20//s):
                        ng+=12
                else:
                    bend=bool(vx or vy) and (vx,vy)!=(dx,dy)
                    if at_join and not safe_join(p,dx,dy):
                        continue
                    if q in goal:
                        if not safe_join(q,-dx,-dy):
                            continue
                        # For a capacitor-to-tree search the tee is the LAST
                        # point. Reserve a straight approach for the new wedge
                        # just as we do on departure from a tree.
                        if getattr(self,"check_arrival",False) and any(a*dx+b*dy==0 for a,b in arms.get(q,())):
                            need=max(self.rules[n]["width"],self.rules[n]["branch"])/2+.8
                            hops=ceil(need/(s*hypot(dx,dy)))
                            if any(prev.get((x-i*dx,y-i*dy,z))!=(x-(i+1)*dx,y-(i+1)*dy,z)
                                   for i in range(hops-1)):
                                continue
                    if bend and vx*dx+vy*dy<=0:
                        continue
                    ng=g+(14+distance*1.4 if dx and dy else 10+distance)
                    if bend:
                        ng+=turn
                    if bend and (not plain or p in prev):
                        ng+=18 if plain else 23+5*(self.trial%4)
                    if not plain and (q[0],q[1],z) in self.avoid:
                        ng+=10 if not ground else 0
                    if kind not in ("power","ground"):
                        for ax,ay in self.opposite.get(q,()):
                            if dx*ax+dy*ay:
                                ng+=cross_cost if dx*ay!=dy*ax else cross_cost*2
                        if q in self.escapes[n]:
                            ng+=80
                        if q in self.same_pitch:
                            ng+=quiet+(8 if not critical else 20)
                    if q in near:
                        ng+=quiet+(4 if critical else 1)
                    if ground and z==1 and self.ref:
                        ng+=8+3*self.trial
                    if not ground and z==2:
                        ng+=penalty_top+(18 if critical else 0)+2*(self.trial%4)
                    if kind=="bus" and q in self.guides:
                        ng-=2
                if ng<cost.get(q,10**10):
                    cost[q]=ng
                    prev[q]=p
                    heappush(queue,(ng+weight*_octile(q,target),ng,q))
        raise ValueError(f"{n} 找不到满足间距和转角的通路")

    def commit(self,n,nodes,width,role):
        s=self.step
        start=nodes[0]
        last_dir=None
        before=len(self.lines)
        v0=len(self.vias)
        kind=self.rules[n]["class"]
        def segment(p):
            self.lines.append([n,p[2],start[0]*s,start[1]*s,p[0]*s,p[1]*s,width])
        for p,q in zip(nodes,nodes[1:]):
            direction=(q[0]-p[0],q[1]-p[1])
            if last_dir and last_dir!=direction:
                segment(p)
                start=p
            if p[2]!=q[2]:
                radius=self.cfg["via"]/2
                self.vias.append([n,p[0]*s,p[1]*s,self.cfg["drill"],self.cfg["via"]])
                self.obstacles.append((p[0]*s,p[1]*s,radius,radius,(1,2),n))
                start=q
                last_dir=None
            else:
                last_dir=direction
                dx,dy=direction
                self.arms[n][p].add((dx,dy))
                self.arms[n][q].add((-dx,-dy))
                for t in (0,.5):
                    self.obstacles.append(((p[0]+dx*t)*s,(p[1]+dy*t)*s,width/2,width/2,(p[2],),n))
                if kind in FAST and p[2]==1:
                    margin=ceil((width/2+(self.cfg["clockClearance"] if kind=="clock" else self.cfg["fastClearance"]))/s)
                    for i in range(-margin,margin+1):
                        for j in range(-margin,margin+1):
                            if hypot(i,j)<=margin:
                                self.clock_shadow.add((p[0]+i,p[1]+j,3-p[2]))
                                self.clock_via.add((p[0]+i,p[1]+j))
                if kind not in ("power","ground"):
                    if p[2]==1:
                        self.return_penalty.add(p[:2])
                    for x0,y0 in (p[:2],q[:2]):
                        self.opposite[x0,y0,3-p[2]].add((dx,dy))
                    spacing=ceil(self.cfg["threeW"]*width/s)
                    for k in range(-spacing,spacing+1):
                        if abs(k)*s*hypot(dx,dy)<self.cfg["threeW"]*width:
                            self.same_pitch.add((p[0]-dy*k,p[1]+dx*k,p[2]))
                    for k in range(1,ceil((4*width)/s)+1):
                        if k*s*hypot(dx,dy)<4*width:
                            for side in (-k,k):
                                self.avoid.add((p[0]-dy*side,p[1]+dx*side,p[2]))
                                # Diagonal offsets also need the interleaved half-pitch rows.
                                if dx and dy:
                                    self.avoid.add((p[0]-dy*side+dx,p[1]+dx*side,p[2]))
                if kind=="bus":
                    for k in (-4,4):
                        self.guides.add((p[0]-dy*k,p[1]+dx*k,p[2]))
        if last_dir:
            segment(nodes[-1])
        # An endpoint matters too, in particular the last point of a short stub.
        if last_dir:
            self.obstacles.append((nodes[-1][0]*s,nodes[-1][1]*s,width/2,width/2,(nodes[-1][2],),n))
        self.paths.append(dict(net=n,role=role,width=width,first=before,count=len(self.lines)-before,
                               vias=len(self.vias)-v0))

    def plane_drops(self,n):
        """One short escape to the reference plane per local ground contact."""
        s=self.step
        width=self.rules[n]["branch"]
        blocked,no_via,_,m=self.masks(n,width)
        vm=ceil((self.cfg["edge"]+self.cfg["via"]/2+6)/s)
        points=sorted(self.points[n])
        for ports in points:
            p=ports[0]
            x,y,z=p
            if z!=1 or p in blocked:
                raise ValueError(n+" 地焊盘无法从顶层引出")
            best=None
            for dx,dy in DIRECTIONS[:-1]:
                for i in range(1,1+int(160/(s*hypot(dx,dy)))):
                    a,b=x+dx*i,y+dy*i
                    if min(a,b,self.nx-a,self.ny-b)<m or (a,b,1) in blocked:
                        break
                    if min(a,b,self.nx-a,self.ny-b)<vm or (a,b) in no_via:
                        continue
                    if any(hypot(a*s-u,b*s-v)<diam+self.rules[n]["gap"] for _,u,v,_,diam in self.vias):
                        continue
                    score=i*hypot(dx,dy)*s+(7 if dx*dy else 0)+(2 if a%2 or b%2 else 0)
                    option=(score,i,dx,dy)
                    if best is None or option<best:
                        best=option
                    break
            if not best:
                raise ValueError(n+" 无法在 160 mil 内设置安全地过孔")
            _,count,dx,dy=best
            nodes=[(x+dx*i,y+dy*i,1) for i in range(count+1)]
            nodes.append((*nodes[-1][:2],2))
            self.commit(n,nodes,width,"planeDrop")

    def through(self,n,start,end,width,points):
        """Search each span on the top layer, carrying direction across guides."""
        route=[]
        for x,y in points:
            if x%self.step or y%self.step:
                raise ValueError(f"{n} 引导点须对齐 {self.step} mil 网格")
        start=[p for p in start if p[2]==1]
        end=[p for p in end if p[2]==1]
        if not start or not end:
            raise ValueError(n+" 顶层主干需要可从顶层引出的端点")
        goals=[[(x//self.step,y//self.step,1)] for x,y in points]+[end]
        for target in goals:
            incoming=None
            if len(route)>1:
                incoming=tuple(route[-1][i]-route[-2][i] for i in (0,1))
            span=self.path(n,start,target,width,False,incoming)
            route.extend(span[1:] if route else span)
            start=[route[-1]]
        if len(set(route))!=len(route):
            raise ValueError(n+" 引导点造成主干回折")
        return route

    def tree(self,n):
        rule=self.rules[n]
        todo=list(self.points[n])
        rev={tuple(pt):key for key,pt in self.locs[n].items()}
        if len(todo)<2:
            return
        source=self.locs[n].get(rule.get("root"))
        # Local decouplers belong to their supply pin, not to the nearest trunk.
        replacements={}
        for pin,key in self.bypass[n]:
            first,second=self.locs[n][pin],self.locs[n][key]
            if first==second:
                raise ValueError("去耦引脚重叠")
            is_output=rule.get("root")==key
            link_width=rule["width"] if is_output or len(todo)==2 else rule["branch"]
            # Keep the chip-to-cap trace on the component side. Inlet and
            # outlet current direction are distinguished in the report.
            bypass=self.path(n,second,first,link_width,False)
            self.commit(n,bypass,link_width,"bypass")
            self.paths[-1].update(capacitor=pin,powerPin=key,fromSource=is_output)
            if second in replacements:
                raise ValueError("一个引脚指定多个去耦入口，请明确并联支路 "+key)
            self.protected[n].append((key,pin,bypass,link_width))
            replacements[second]=first
            todo.remove(second)
            if source==second:
                source=first
        if len(todo)<2:
            return
        pairs=[(a,b) for a,b in combinations(todo,2) if source is None or source in (a,b)]
        if rule["class"]=="power" and rule["width"]>rule["branch"]:
            blocked=self.masks(n,rule["width"])[0]
            pairs=[(u,v) for u,v in pairs if set(u)-blocked and set(v)-blocked]
            if not pairs:
                raise ValueError(n+" 主干太宽，无法安全引出")
        if "trunkEnd" in rule:
            end=self.locs[n].get(rule["trunkEnd"])
            end=replacements.get(end,end)
            pairs=[(u,v) for u,v in pairs if end in (u,v)]
            if not pairs:
                raise ValueError(n+" 指定主干终点无可行端口")
        a,b=max(pairs,key=lambda ab:_octile(ab[0][0],ab[1][0]))
        if rule["class"]=="bus" and source is None and self.trial!=2:
            aligned=[(u,v) for u,v in pairs if len(u)==len(v)==2 and
                     (u[0][0]==v[0][0] or u[0][1]==v[0][1])]
            if aligned:
                a,b=max(aligned,key=lambda ab:_octile(ab[0][0],ab[1][0]))
        if a==source or (source is None and self.trial%2):
            a,b=b,a
        todo.remove(a)
        todo.remove(b)
        allowed=rule.get("maxVias",0 if rule["class"] in FAST else 500)
        try:
            if rule.get("through"):
                route=self.through(n,b,a,rule["width"],rule["through"])
            elif a in replacements.values() and b not in replacements.values():
                route=self.path(n,a,b,rule["width"],allowed)[::-1]
            else:
                route=self.path(n,b,set(a),rule["width"],allowed)
        except ValueError as exc:
            raise ValueError(f"{n} 主干 {rev.get(tuple(b),'?')}→{rev.get(tuple(a),'?')} 无路（{exc}）")
        self.commit(n,route,rule["width"],"trunk")
        tree=set(route)|set(a)|set(b)
        if todo and self.plane_only and rule["class"]=="power":
            # Keep the wide supply trunk and direct decouplers in place while
            # the fine-pitch buses escape. Complete remaining taps last.
            self.pending.append((n,tree,todo,replacements))
        else:
            self.branches(n,tree,todo,replacements)

    def branches(self,n,tree,todo,replacements):
        rule=self.rules[n]
        rev={tuple(pt):key for key,pt in self.locs[n].items()}
        allowed=rule.get("maxVias",0 if rule["class"] in FAST else 500)
        while todo:
            # Every point on the existing trunk is a possible junction.
            p=min(todo,key=lambda dest:min(_octile(t,dest[0]) for t in tree))
            todo.remove(p)
            # A wide trace may already traverse the target pad off-centre.
            # Avoid adding a tiny orthogonal spur wholly inside that pad.
            target_pin=self.pins[rev[tuple(p)]]
            x,y,w,h,layers=pad_box(target_pin)
            if any(z in layers and abs(i*self.step-x)<w*.8 and abs(j*self.step-y)<h*.8
                   for i,j,z in tree):
                continue
            left=allowed-sum(v[0]==n for v in self.vias)
            try:
                if p in replacements.values():
                    branch=self.path(n,p,tree,rule["branch"],left>0)[::-1]
                else:
                    branch=self.path(n,tree,set(p),rule["branch"],left>0)
            except ValueError as exc:
                raise ValueError(f"{n} 分支到 {rev.get(tuple(p),'?')} 无路（{exc}）")
            self.commit(n,branch,rule["branch"],"branch")
            tree.update(branch)
            tree.update(p)

    def lanes(self,group):
        """Route the entire bundle on top or discard this candidate."""
        if group["mode"]=="fanout":
            from .fanout import centered_lanes
            lanes=centered_lanes(group,self.points,self.step)
            for n,nodes in zip(group["nets"],lanes):
                width=self.rules[n]["width"]
                blocked,_,_,m=self.masks(n,width)
                if any(p in blocked or min(p[0],p[1],self.nx-p[0],self.ny-p[1])<m for p in nodes):
                    raise ValueError(n+" 对称扇出通道受阻")
                self.commit(n,nodes,width,"fanout")
            return
        base=None
        side=None
        for index,n in enumerate(group["nets"]):
            rule=self.rules[n]
            points=self.points[n]
            if len(points)!=2 or not all(any(p[2]==1 for p in ps) for ps in points):
                raise ValueError("严格平行线组须有两端且均可从顶层引出")
            a,b=sorted([next(p for p in ps if p[2]==1) for ps in points])
            dx,dy=b[0]-a[0],b[1]-a[1]
            if dx==dy==0 or (dx and dy and abs(dx)!=abs(dy)):
                raise ValueError(n+" 端点未按轴向或 45° 对齐，请调整布局")
            if base is not None:
                u,v=base
                offset=((a[0]-u[0])*dy-(a[1]-u[1])*dx)*self.step/hypot(dx,dy)
                if side is None:
                    side=1 if offset>0 else -1
                pitch=side*offset
                along=(a[0]-u[0])*dx+(a[1]-u[1])*dy
                if (along or (dx,dy)!=(v[0]-u[0],v[1]-u[1]) or
                        abs(pitch-index*group["pitch"])>0.01):
                    raise ValueError(n+" 中心距或方向不符合平行组")
            else:
                base=a,b
            count=max(abs(dx),abs(dy))
            nodes=[(a[0]+dx*i//count,a[1]+dy*i//count,1) for i in range(count+1)]
            blocked,_,_,m=self.masks(n,rule["width"])
            if any(p in blocked or min(p[0],p[1],self.nx-p[0],self.ny-p[1])<m for p in nodes):
                raise ValueError(n+" 等距通道受阻，请调整摆件或禁布区")
            self.commit(n,nodes,rule["width"],group["mode"])

    def candidate(self,trial):
        self.trial=trial
        self.pending=[]
        self.guides=set()
        self.opposite=defaultdict(set)
        self.same_pitch=set()
        self.protected=defaultdict(list)
        self.avoid=set()
        self.arms=defaultdict(lambda:defaultdict(set))
        self.return_penalty=set()
        self.clock_shadow=set()
        self.clock_via=set()
        # Larger boards (up to 32 parts / 300 pads) need more than the R1
        # board's original 550k expansion budget for their power trees.
        self.budget=8000000
        if not hasattr(self,"pad_fixed"):
            self.pad_fixed=list(self.fixed)
        self.fixed=list(self.pad_fixed)
        self.rasters={}
        self.lane_reservations=[]
        # Outward breakout lanes on fine-pitch packages. Leave space for the
        # adjacent signals before laying a supply across their only exit.
        if self.step==5 and trial%5!=4:
            for pad in self.pads:
                n=pad["net"]
                if not n or self.rules[n]["class"] in ("power","ground"):
                    continue
                x,y,w,h,z=pad_box(pad)
                if max(w,h)<2*min(w,h) or min(w,h)>8:
                    continue
                siblings=[p for p in self.pads if p["ref"]==pad["ref"]]
                center=lambda k:sum(p[k] for p in siblings)/len(siblings)
                window=65 if trial%2==0 else 45
                if w>h and x>center("x"):
                    window=(215,310,410,175,105)[trial%5]
                offset=window/2
                along=1 if (x>center("x") if w>h else y>center("y")) else -1
                r=self.rules[n]["width"]/2
                if w>h:
                    self.fixed.append((x+along*(w+offset),y,offset+r,r,z,n))
                else:
                    self.fixed.append((x,y+along*(h+offset),r,offset+r,z,n))
        self.obstacles=list(self.fixed)
        self.lines,self.vias,self.paths=[],[],[]
        def priority(n):
            kind=self.rules[n]["class"]
            size=len(self.points[n])
            rank=self.priority[n]
            # Explicit class and net priorities take precedence. Diversify
            # equal-density choices on later attempts without demoting fast nets.
            density=rank["density"]
            return (self.cfg["order"].index(kind),self.rules[n].get("priority",50),
                    not rank["criticalRefs"],-density,self.tie_rank.get(n,100),
                    size if trial%2 else -size,n[::-1] if trial%4==2 else n)
        order=sorted(self.points,key=priority)
        done=set()
        committed=[]
        bus_reserved=False
        for name in order:
            self.start_index=len(self.obstacles)
            if not bus_reserved and trial!=2:
                # Reserve straight through-hole lanes together before fan-out.
                bus_reserved=True
                for lane in order:
                    if self.rules[lane]["class"]!="bus":
                        continue
                    for a,b in combinations(self.points[lane],2):
                        if len(a)==len(b)==2 and (a[0][0]==b[0][0] or a[0][1]==b[0][1]):
                            x,y=[q*self.step for q in a[0][:2]]
                            u,v=[q*self.step for q in b[0][:2]]
                            r=self.rules[lane]["width"]/2
                            self.lane_reservations.append(((x+u)/2,(y+v)/2,abs(x-u)/2+r,abs(y-v)/2+r,(1,),lane))
                            break
            if name in done:
                continue
            committed.extend(self.groups[name]["nets"] if name in self.groups else [name])
            if self.drops and name==self.ref:
                self.plane_drops(name)
                done.add(name)
            elif name in self.groups:
                self.lanes(self.groups[name])
                done.update(self.groups[name]["nets"])
            else:
                self.tree(name)
                done.add(name)
        for args in self.pending:
            self.start_index=len(self.obstacles)
            self.branches(*args)
        if not self.lines:
            raise ValueError("没有可连接的网络")
        result=dict(lines=self.lines,vias=self.vias,step=self.step,width=WIDTH,
                    clearance=self.cfg["gap"],paths=self.paths,rules=self.rules,
                    reference=self.ref,edge=self.cfg["edge"],bounds=self.bounds,order=committed,
                    keepouts=self.rects,groups=self.cfg["groups"],planeDrops=self.drops)
        result.update(referenceOnly=self.plane_only,strictSignals=self.cfg["strictSignals"],priority=self.priority,threeW=self.cfg["threeW"],holes=self.holes)
        result["junctionBevel"]=self.cfg.get("junctionBevel",8)
        result["bevels"]=bevels(result["lines"],result["junctionBevel"])
        from .finishing import polish
        # Reuse final obstacle masks, including clock shadows, protected
        # capacitor legs, through-hole antipads and the edge/keepout rules.
        self.start_index=len(self.obstacles)
        refined=polish(result,self.pads,lambda n,w:self.masks(n,w)[0])
        if refined["finishing"]["edits"]:
            try:
                return self.validate(refined)
            except ValueError:
                # A changed entry may have insufficient room for the final copper.
                return self.validate(result)
        return self.validate(refined)

    def validate(self,result):
        result["teardrops"],result["dropReport"]=generate_drops(result,self.pads) if self.cfg["teardrops"] else ([],{"count":0,"disabled":True})
        result["audit"]=audit(result,self.pads,planning=True)
        result["quality"]=trace_quality(result,result["lines"])
        require_spacing(result,result["quality"])
        result["audit"]["score"]+=penalty(result["quality"])
        return result

    def candidates(self, progress=None, *, strategy=None, record=None):
        """Run the unchanged baseline first, then bounded model-directed passes."""
        good=[]
        attempts=[]
        def rank(r):
            return (r["audit"]["longParallel"] if self.plane_only else 0,
                    r["audit"]["score"])
        def attempt(trial, guided=False):
            number=len(attempts)+1
            row=dict(passNumber=number)
            if strategy:
                row.update(origin="ai" if guided else "local",seed=trial+1)
            attempts.append(row)
            try:
                result=self.candidate(trial)
            except ValueError as exc:
                row["error"]=str(exc)
                return
            a=result["audit"]
            from .signoff import parallel_risks
            risks=parallel_risks(result,{"tracks":result["lines"]})
            a["longParallel"]=len(risks)
            a["score"]+=len(risks)*1500
            row.update(score=a["score"],vias=len(result["vias"]),length=a["length"],
                       segments=len(result["lines"]),corners=a["corners"],parallelRisks=len(risks))
            result["selected"]=number
            for other in good:
                if other["lines"]==result["lines"] and other["vias"]==result["vias"]:
                    if strategy:
                        row["duplicateOf"]=other["selected"]
                    return
            good.append(result)
        passes=self.cfg["passes"]
        for trial in range(passes):
            if progress:
                progress(f"自主寻路 {trial+1}/{passes} · 检查回流、线宽和转角")
            attempt(trial)
        if strategy:
            from .route_ai import COST,plan,Replay
            if record is None:
                record={}
            if progress:
                progress("离线复用 AI 策略 · 核对布局与规则" if isinstance(strategy,Replay) else "请求 AI 规划 · 发送编号网络与本地试布摘要")
            best=min(good,key=rank,default=None)
            focus=plan(self,best,strategy,record)
            # Reuse the most promising seed so the model competes on the same
            # obstacles. Follow with different seeds to escape local dead ends.
            seed=best["selected"]-1 if best else 0
            count=min(3,passes)
            record.update(extraPasses=count)
            try:
                for i in range(count):
                    # A global change can disturb unrelated nets. If two
                    # passes have not improved the baseline, isolate the
                    # model's two highest-ranked requests on the same seed.
                    narrow=(i==2 and best is not None and len(focus)>2
                            and min(map(rank,good))>=rank(best))
                    active=list(focus)[:2] if narrow else list(focus)
                    self.bias={n:COST[focus[n]] for n in active}
                    self.tie_rank={n:j for j,n in enumerate(active)}
                    if progress:
                        progress(f"AI 引导寻路 {i+1}/{count} · {len(active)} 个重点网络，沿用原约束")
                    attempt(seed if narrow else (seed+i)%passes,True)
                    attempts[-1]["focus"]=active
            finally:
                self.bias={}
                self.tie_rank={}
            record.update(feasible=sum("error" not in x for x in attempts[passes:]),
                          unique=sum(x["selected"]>passes for x in good))
        if not good:
            raise ValueError("全部候选不满足布线约束。"+" / ".join(dict.fromkeys(a["error"] for a in attempts)))
        for item in good:
            item["attempts"]=attempts
        return sorted(good,key=rank)

    def run(self):
        return self.candidates()[0]
