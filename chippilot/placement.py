"""Deterministic functional floorplanning from local package pad coordinates (mil)."""
from collections import defaultdict
from math import ceil, hypot, sqrt
import re

from .copper import pad_box
from .route_rules import classify


def turn(x, y, rotation):
    # JLCEDA angles are counterclockwise, board coordinates are Y down.
    for _ in range(rotation // 90):
        x, y = y, -x
    return x, y


def floorplan(parts, expected, pads, cfg):
    local = defaultdict(list)
    for p in pads:
        local[p["ref"]].append(p)
    if set(parts) != set(local):
        raise ValueError("测量封装与原理图器件不一致")
    def kind(net):
        return cfg["nets"].get(net, {}).get("class", classify(net))
    def is_ic(r):
        return bool(re.match(r"^(U|IC)\d", r, re.I))

    power, signals, ground, clocks = (defaultdict(set) for _ in range(4))
    for (r, pin), net in expected.items():
        k = kind(net)
        if k == "power":
            power[r].add(net)
        elif k == "ground":
            ground[r].add(net)
        else:
            signals[r].add(net)
            if k == "clock":
                clocks[r].add(net)

    chips = sorted(filter(is_ic, parts))
    regulators = {r for r in chips if (len(power[r]) > 1 and len(signals[r]) < 3)
                  or re.search(r"1117|LDO|REGULATOR|DC-DC|BUCK", parts[r].get("parttype", ""), re.I)}
    critical=set(cfg["criticalRefs"])
    critical.update(r for r,part in parts.items() if
                    re.search(r"DDR[2-5]?|SDRAM|TRANSCEIVER|RF_FRONT",part.get("parttype",""),re.I))
    mcu = max((r for r in chips if r not in regulators),
              key=lambda r: (len(local[r]), len(signals[r])), default=None)
    crystals = {r for r in parts if clocks[r] and r != mcu and
                (re.match(r"^(X|Y|XTAL)\d", r, re.I) or
                 re.search(r"CRYSTAL|XTAL|OSCILLATOR", parts[r].get("parttype", ""), re.I))}
    # Infer only two-terminal, unambiguous rail-to-ground capacitors. Explicit
    # associations always win, including multiple bypass caps on a single pin.
    pairs = dict(cfg["decoupling"])
    used = set(pairs.values())
    targets = defaultdict(list)
    for r in sorted(chips, key=lambda r: (r not in regulators, r != mcu, r)):
        for p in local[r]:
            if p["net"] in power[r]:
                targets[p["net"]].append(r+"."+p["pin"])
    caps = [r for r in sorted(parts) if re.fullmatch(r"C\d+", r, re.I)
            and len(local[r]) == 2 and len(power[r]) == 1 and ground[r] and r not in pairs]
    for r in caps:
        rail = next(iter(power[r]))
        choices = [t for t in targets[rail] if t not in used]
        if choices:
            occurrences = [t.split(".")[0] for t in used]
            key = min(choices, key=lambda t: occurrences.count(t.split(".")[0]))
            pairs[r] = key
            used.add(key)

    def zone(r):
        if r == mcu:
            return "主控"
        if r in regulators or (power[r] and not signals[r] and r.startswith("J")):
            return "电源输入与稳压"
        if r in crystals or (r.startswith("C") and clocks[r]):
            return "晶振与时钟"
        if r.startswith(("J", "P", "CN")):
            return "接口"
        if any("SPI" in n.upper() for n in signals[r]):
            return "SPI 外设"
        if any("I2C" in n.upper() or "SCL" in n.upper() or "SDA" in n.upper() for n in signals[r]):
            return "I²C 外设"
        return "外设与交互"

    zones = defaultdict(list)
    for r in sorted(parts):
        zones[zone(pairs[r].split(".")[0] if r in pairs else r)].append(r)

    # Bounds include pad extents, even for off-centre footprint origins.
    envelopes = {}
    for r in parts:
        for rotation in (0, 90, 180, 270):
            boxes = []
            for p in local[r]:
                x, y, w, h, _ = pad_box(p)
                x, y = turn(x, y, rotation)
                if rotation % 180:
                    w, h = h, w
                boxes.append((x-w, y-h, x+w, y+h))
            envelopes[r, rotation] = tuple(fn(box[i] for box in boxes)
                                            for i, fn in enumerate((min, min, max, max)))
    length = ceil(sqrt(len(parts))) * 680
    W, H = cfg["bounds"] or [max(1700, length), max(1500, round(length*.8))]
    positions, angles, occupied = {}, {}, list(cfg["keepouts"])
    for x,y,diameter in cfg["mountingHoles"]:
        reach=diameter/2+cfg["holeClearance"]
        occupied.append((x-reach,y-reach,x+reach,y+reach))
    margin = max(cfg["edge"], 65)
    def rect(r, pos, angle):
        a, b, c, d = envelopes[r, angle]
        x, y = pos
        return (x+a, y+b, x+c, y+d)
    def clear(box):
        a, b, c, d = box
        return (min(a, b, W-c, H-d) >= margin and
                all(a >= u+36 or c <= x-36 or b >= v+36 or d <= y-36
                    for x, y, u, v in occupied))
    def place(r, pos, angle):
        positions[r], angles[r] = list(pos), angle
        occupied.append(rect(r, pos, angle))
    def absolute(r, pad):
        a, b = turn(pad["x"], pad["y"], angles[r])
        return positions[r][0]+a, positions[r][1]+b
    for r, pos in cfg["positions"].items():
        place(r, pos, cfg["rotations"].get(r, 0))

    def priority(r):
        if r == mcu:
            return 0
        if r in pairs and pairs[r].split(".")[0] in positions:
            return 1
        if r in crystals:
            return 2
        if r in regulators or (r in critical and r not in pairs):
            return 3
        if is_ic(r):
            return 4
        if r in pairs:
            return 8
        if r.startswith("J"):
            return 6
        return 5
    while len(positions) < len(parts):
        r = min(set(parts)-set(positions), key=lambda r: (priority(r), -len(signals[r]), r))
        near = []
        if r in pairs:
            chip, pin = pairs[r].split(".", 1)
            pinpad = next((p for p in local[chip] if p["pin"] == pin), None)
            if chip not in positions or not pinpad:
                raise ValueError("未找到去耦电源脚 "+pairs[r])
            near = [(absolute(chip, pinpad), pinpad["net"])]
        else:
            for q in positions:
                for p in local[q]:
                    n = p["net"]
                    if n and (n in signals[r] or (not signals[r] and n in power[r])):
                        near.append((absolute(q, p), n))
        anchors = {"主控":(.52,.5), "电源输入与稳压":(.17,.24),
                   "I²C 外设":(.24,.62), "SPI 外设":(.76,.35),
                   "接口":(.86,.73), "外设与交互":(.6,.78)}
        ax, ay = anchors.get(zone(r), (.5,.5))
        cx, cy = ax*W, ay*H
        if near:
            cx = sum(a for (a, b), _ in near)/len(near)
            cy = sum(b for (a, b), _ in near)/len(near)
        # Search around the connected pads first. Allow orthogonal rotations
        # for passives and peripheral ICs. Explicit positions/angles are fixed.
        rotations = ([cfg["rotations"][r]] if r in cfg["rotations"] else
                     [0] if r == mcu or r.startswith(("J", "P", "CN")) else [0,90,180,270])
        best = None
        pitch = 10 if r in pairs or r in crystals else 40
        for radius in range(0, ceil(max(W, H)/pitch)+1):
            if best and radius*pitch > best[3]+120:
                break
            offsets = {(i, j) for i in range(-radius, radius+1) for j in (-radius, radius)}
            offsets.update((j, i) for i, j in list(offsets))
            for i, j in offsets:
                x, y = round(cx/5)*5+i*pitch, round(cy/5)*5+j*pitch
                for angle in rotations:
                    if not clear(rect(r, (x,y), angle)):
                        continue
                    score = .12*hypot(x-cx, y-cy)
                    if r not in pairs and r not in crystals:
                        score += .35*hypot(x-ax*W, y-ay*H)
                    for (a,b), n in near:
                        offsets_n = (turn(p["x"],p["y"],angle) for p in local[r] if p["net"] == n)
                        dist = min(hypot(x+u-a,y+v-b) for u,v in offsets_n)
                        score += dist*(3 if kind(n)=="clock" else 1)
                    item = (round(score,4), angle, (x,y), radius*pitch)
                    if not best or item < best:
                        best = item
        if not best:
            raise ValueError("分区布局无可用位置，请扩大板框或指定布局 "+r)
        place(r, best[2], best[1])
    return dict(bounds=[W,H], positions=positions, rotations=angles,
                zones=dict(zones), decoupling=pairs)

