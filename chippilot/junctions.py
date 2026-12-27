"""Octilinear centreline topology and copper bevels, in board coordinates (mil)."""
from collections import defaultdict
from itertools import combinations
from math import hypot


def _cross(dx, dy, u, v):
    return dx*v - dy*u


def _spans(lines):
    """Undo editor splits without discarding changes in width."""
    grouped = defaultdict(list)
    for net, layer, x, y, u, v, width in lines:
        dx, dy = u-x, v-y
        if not (dx or dy) or (dx and dy and abs(dx) != abs(dy)):
            raise ValueError(f"{net} 存在零长或非 45° 网格线段")
        if dx:
            slope = int(dy/dx)
            key = net, layer, width, 1, slope, y-slope*x
            grouped[key].append(sorted((x, u)))
        else:
            grouped[net, layer, width, 0, 1, x].append(sorted((y, v)))
    for (net, layer, width, dx, dy, intercept), ranges in sorted(grouped.items()):
        spans = []
        for lo, hi in sorted(ranges):
            if spans and lo <= spans[-1][1]:
                spans[-1][1] = max(hi, spans[-1][1])
            else:
                spans.append([lo, hi])
        for lo, hi in spans:
            x, y = (lo, intercept+dy*lo) if dx else (intercept, lo)
            yield net, layer, (x, y, dx, dy, hi-lo, width)


def nodes(lines):
    """Include end-on-span tees and interior crossings, even before CAD splits them."""
    by_layer = defaultdict(list)
    for net, layer, seg in _spans(lines):
        by_layer[net, layer].append(seg)
    for (net, layer), spans in by_layer.items():
        points = defaultdict(dict)
        def add(seg, t):
            x, y, dx, dy, length, width = seg
            arms = points[x+dx*t, y+dy*t]
            for sign, run in ((-1,t), (1,length-t)):
                if run > 0:
                    ray = (dx*sign, dy*sign)
                    arms[ray] = max(arms.get(ray, (0,0)), (width,run*hypot(dx,dy)))
        for seg in spans:
            add(seg, 0)
            add(seg, seg[4])
        for first, second in combinations(spans, 2):
            x,y,dx,dy,a,_ = first
            u,v,du,dv,b,_ = second
            det = _cross(dx,dy,du,dv)
            if not det:
                continue
            t = _cross(u-x,v-y,du,dv)/det
            s = _cross(u-x,v-y,dx,dy)/det
            if 0 <= t <= a and 0 <= s <= b:
                add(first,t)
                add(second,s)
        for (x,y), rays in sorted(points.items()):
            if len(rays) >= 2:
                yield (net,layer,x,y), rays


def analyse(lines):
    stats = dict(turns45=0, rightAngles=0, acuteAngles=0, junctions=0,
                 junctionRight=0, junctionAcute=0, issues=[])
    sectors = []
    for key, arms in nodes(lines):
        branch = len(arms) > 2
        stats["junctions"] += int(branch)
        for a,b in combinations(sorted(arms), 2):
            dot = a[0]*b[0]+a[1]*b[1]
            if dot < 0:
                if not branch and _cross(*a,*b):
                    stats["turns45"] += 1
            elif branch and dot == 0:
                # An intervening ray already creates an invalid 45 degree fork.
                if (a[0]+b[0], a[1]+b[1]) not in arms:
                    sectors.append((key, a, b, arms[a], arms[b]))
            else:
                name = "junctionAcute" if branch else ("acuteAngles" if dot else "rightAngles")
                stats[name] += 1
                stats["issues"].append(list(key))
    stats["junctionRight"] = len(sectors)
    return stats, sectors


def corner_stats(lines):
    return analyse(lines)[0]

def _wedge(sector, size):
    """Bridge the inside gap with a diagonal edge. Bury both tips in the traces."""
    (net,layer,x,y), a,b, (wa,la), (wb,lb) = sector
    norm = hypot(*a)
    # The corner of the copper void lies wb/2 along a and wa/2 along b.
    room = min(la-wb/2, lb-wa/2)
    if room < 0.8:
        raise ValueError(f"{net} 分支太短，无法在 ({x},{y}) 完成倒角")
    overlap = min(0.6, room/4)
    leg = min(size, min(wa,wb), room-overlap)
    u = (wb/2-overlap)/norm
    v = (wa/2-overlap)/norm
    shift = round((leg+2*overlap)/norm, 2)
    px = round(x+u*a[0]+v*b[0],2)
    py = round(y+u*a[1]+v*b[1],2)
    def tip(ray):
        return [round(px+ray[0]*shift,2),round(py+ray[1]*shift,2)]
    return [net, layer, [[x,y], tip(a), tip(b)]]


def bevels(lines, size):
    stats, sectors = analyse(lines)
    if stats["issues"]:
        net,layer,x,y = stats["issues"][0]
        raise ValueError(f"{net} 第 {layer} 层 ({x},{y}) 存在直角、锐角转弯或锐角分叉")
    return [_wedge(s, size) for s in sectors]


def canonical(fills):
    """CAD may change the polygon winding or the starting vertex."""
    values = []
    for net, layer, pts in fills:
        if len(pts)!=3 or layer not in (1,2) or not net:
            raise ValueError("接点倒角铜区格式错误")
        values.append((net, layer, sorted((round(x,4),round(y,4)) for x,y in pts)))
    return sorted(values)

