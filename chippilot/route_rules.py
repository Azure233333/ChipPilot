"""Validated routing constraints. All board distances are in mil."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[1] / "config" / "routing.json"
ORDER = ("ground", "power", "clock", "pair", "highSpeed", "sensitive", "bus", "signal")
FAST = {"clock", "pair", "highSpeed", "sensitive"}


def classify(name):
    n = name.upper()
    if re.fullmatch(r"(?:[ADP]?GND\d*|VSS[A-Z0-9]*|0V|GND_[A-Z0-9_]+)", n):
        return "ground"
    if re.fullmatch(r"(?:[AD]?V(?:IN|OUT|DD|CC|BAT|BUS|SYS|PP)[A-Z0-9_]*|\+?\d+(?:\.\d+)?V\d*)(?:_[A-Z0-9_]+)?", n):
        return "power"
    if re.search(r"(?:_P|_N|_DP|_DM|USB\d*D[MP]|D[+-])$", n) and not n.endswith(("_EN_N","RESET_N","CS_N")):
        return "pair"
    if re.search(r"CLK|CLOCK|SYNC|STROBE|XTAL|XIN$|XOUT$|OSC(?:32)?(?:_|IN|OUT)|(?:^|_)(?:HSE|LSE|SCK\d*)(?:$|_)|MCO\d*($|_)", n):
        return "clock"
    if re.search(r"USB|HDMI|LVDS|SDIO|SDMMC|DDR|ETH_|MIPI|PCIE|QSPI", n):
        return "highSpeed"
    if re.search(r"ADC|DAC|VREF|AIN|(?:^|_)RF(?:$|_|\d)|ANT|AUDIO|SENSE", n):
        return "sensitive"
    if re.search(r"I2C|SDA|SCL|SPI|MOSI|MISO|USART|UART|CAN_|BUS_|^D\d+$", n):
        return "bus"
    return "signal"


def number(value, lo=0, hi=100000):
    if type(value) not in (int, float) or not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError(f"布线参数须在 {lo} 到 {hi} 之间")
    return value


def keys(obj, allowed):
    if not isinstance(obj, dict) or set(obj) - set(allowed):
        raise ValueError("规则文件包含未知字段或格式错误 " + str(obj)[:120])


def load_rules(path=None):
    def unique(items):
        if len(dict(items)) != len(items):
            raise ValueError("规则文件有重复字段")
        return dict(items)
    def read(p):
        if p.suffix.lower() != ".json" or not p.is_file() or p.stat().st_size > 131072:
            raise ValueError("请选择不超过 128 KiB 的规则 JSON 文件")
        return json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    cfg = read(DEFAULT)
    if path:
        extra = read(Path(path))
        custom_order = extra.pop("order", None)
        if custom_order is not None:
            if (not isinstance(custom_order, list) or len(custom_order) != len(ORDER)
                    or set(custom_order) != set(ORDER)):
                raise ValueError("order 须为 ground/power/clock/pair/highSpeed/sensitive/bus/signal 的排列")
            cfg["order"] = custom_order
        keys(extra, cfg)
        classes = extra.pop("classes", {})
        keys(classes, ORDER)
        for name, values in classes.items():
            keys(values, ("width","branch","gap"))
            cfg["classes"][name].update(values)
        cfg.update(extra)
    if "order" not in cfg:
        cfg["order"] = list(ORDER)
    number(cfg["gap"], 6, 100)
    number(cfg["edge"], 20, 300)
    number(cfg["drill"], 8, 50)
    number(cfg["via"], cfg["drill"]+10, 90)
    if type(cfg["passes"]) != int or not 1 <= cfg["passes"] <= 12:
        raise ValueError("规划次数须为 1–12")
    for k in ("groups","keepouts","currentBands"):
        if not isinstance(cfg[k], list) or len(cfg[k]) > 64:
            raise ValueError(k+" 应为不超过 64 项的列表")
    for k in ("positions","nets"):
        if not isinstance(cfg[k], dict):
            raise ValueError(k+" 需要键值对")
    if cfg["bounds"] is not None:
        if not isinstance(cfg["bounds"],list) or len(cfg["bounds"])!=2:
            raise ValueError("板框需要 [长,宽]")
        for val in cfg["bounds"]:
            number(val,150,16000)
    for p in cfg["positions"].values():
        if not isinstance(p,list) or len(p)!=2:
            raise ValueError("位置需要 [x,y]")
        for x in p:
            number(x)
    for rect in cfg["keepouts"]:
        if not isinstance(rect,list) or len(rect)!=4:
            raise ValueError("禁布区需要 [左,上,右,下]")
        for x in rect:
            number(x)
        if rect[0]>=rect[2] or rect[1]>=rect[3]:
            raise ValueError("禁布区没有面积")
    for field in ("rotations","zones","decoupling"):
        if not isinstance(cfg[field],dict):
            raise ValueError(field+" 需要键值对")
    if any(type(v)!=int or v not in (0,90,180,270) for v in cfg["rotations"].values()):
        raise ValueError("器件旋转角度须为 0/90/180/270")
    if cfg["groundMode"] not in ("auto","tree","drops"):
        raise ValueError("groundMode 需要 auto、tree 或 drops")
    number(cfg["clockClearance"],0,100)
    number(cfg["fastClearance"],0,100)
    number(cfg["junctionBevel"],2,20)
    refs=set()
    for zone,items in cfg["zones"].items():
        if not zone or not isinstance(items,list) or not items or not all(isinstance(i,str) for i in items):
            raise ValueError("功能分区需包含器件位号")
        if len(set(items))!=len(items) or refs.intersection(items):
            raise ValueError("器件分区重复")
        refs.update(items)
    if any(not isinstance(v,str) or "." not in v for v in cfg["decoupling"].values()):
        raise ValueError("去耦目标需要位号.引脚")
    if cfg["currentProfile"] not in (None,"25C-1oz"):
        raise ValueError("未知电流档位配置")
    if cfg["currentProfile"]=="25C-1oz":
        if cfg["currentBands"] and cfg["currentBands"]!=[[0.65,10],[2.3,40]]:
            raise ValueError("25C-1oz 与自定义 currentBands 互斥")
        cfg["currentBands"]=[[0.65,10],[2.3,40]]
    number(cfg["threeW"],3,10)
    number(cfg["orthogonalPenalty"],1,500)
    number(cfg["topPenalty"],1,100)
    number(cfg["antipadClearance"],6,100)
    number(cfg["holeClearance"],10,500)
    number(cfg["densityRadius"],40,1500)
    if type(cfg["referenceOnly"])!=bool:
        raise ValueError("referenceOnly 必须为布尔值")
    if type(cfg["strictSignals"])!=bool:
        raise ValueError("strictSignals 必须为布尔值")
    if type(cfg["teardrops"])!=bool:
        raise ValueError("teardrops 必须为布尔值")
    if not isinstance(cfg["criticalRefs"],list) or not all(isinstance(i,str) and i for i in cfg["criticalRefs"]):
        raise ValueError("关键器件需填写位号列表")
    if not isinstance(cfg["mountingHoles"],list) or len(cfg["mountingHoles"])>64:
        raise ValueError("安装孔最多 64 个")
    for row in cfg["mountingHoles"]:
        if not isinstance(row,list) or len(row)!=3:
            raise ValueError("安装孔需要 [中心 x, 中心 y, 孔径]")
        number(row[0]); number(row[1]); number(row[2],1,2000)
    current = width = 0
    for band in cfg["currentBands"]:
        if not isinstance(band,list) or len(band)!=2 or number(band[0],0.001,1000) <= current:
            raise ValueError("电流档位必须按上限递增，填写 [安培,最小线宽]")
        current, width = band[0], number(band[1], max(width,6), 100)
    return cfg


def resolve(cfg, names):
    names = set(names)
    missing = set(cfg["nets"]) - names
    if missing:
        raise ValueError("指定网络不存在 " + ", ".join(sorted(missing)))
    rules = {}
    for name in sorted(names):
        opts = cfg["nets"].get(name, {})
        keys(opts, ("class","width","branch","gap","root","trunkEnd","through","priority","currentA","branchCurrentA","maxLength","maxVias","impedanceOhm","sheetMilliOhm","viaMilliOhm","maxDropMv"))
        kind = opts.get("class", classify(name))
        if kind not in ORDER:
            raise ValueError("未知网络类别 " + str(kind))
        r = {**cfg["classes"][kind], **opts, "class":kind}
        for field in ("width","branch"):
            number(r[field], 6, 100)
        if "width" in opts and "branch" not in opts:
            r["branch"] = r["width"]
        number(r.get("priority",50),0,100)
        for key in ("root","trunkEnd"):
            if key in r and not isinstance(r[key],str):
                raise ValueError(name+" 主干端点格式错误")
        if "trunkEnd" in r and ("root" not in r or r["root"]==r["trunkEnd"]):
            raise ValueError(name+" 需要不同的主干起点和终点")
        if "through" in opts:
            points=opts["through"]
            if "trunkEnd" not in opts or not isinstance(points,list) or not 1<=len(points)<=12:
                raise ValueError(name+" 顶层主干引导点需要起点、终点和 1 至 12 个坐标")
            for point in points:
                if not isinstance(point,list) or len(point)!=2 or not all(type(v)==int and 0<v<16000 for v in point):
                    raise ValueError(name+" 引导点需要整数 mil 坐标")
        if "branchCurrentA" in r and ("currentA" not in r or kind!="power"):
            raise ValueError(name+" 支路电流需要 power 类和主干 currentA")
        if "currentA" in r:
            amps = number(r["currentA"],0.001,1000)
            # Unless an explicit, aggregate branch budget is known, size every
            # segment for the full load. Never reduce the geometric minimum.
            branch = number(r.get("branchCurrentA",amps),0.001,amps)
            for field,load in (("width",amps),("branch",branch)):
                limit = next((width for a,width in cfg["currentBands"] if load <= a), None)
                if limit is None:
                    raise ValueError(f"{name} 缺少匹配的载流线宽档，需提供板厂核定的 currentBands")
                r[field] = max(r[field], limit)
        if ("sheetMilliOhm" in r or "viaMilliOhm" in r) and "maxDropMv" not in r:
            raise ValueError(name+" 提供了电阻参数，需指定 maxDropMv 预算")
        if "maxDropMv" in r:
            number(r["maxDropMv"],0.001)
            if not all(k in r for k in ("currentA","sheetMilliOhm","viaMilliOhm")):
                raise ValueError(name+" 压降约束缺少电流、方阻或过孔电阻")
            number(r["sheetMilliOhm"],0.0001)
            number(r["viaMilliOhm"],0.0001)
        if "impedanceOhm" in r:
            number(r["impedanceOhm"],1,500)
            if "width" not in opts:
                raise ValueError(name+" 有阻抗目标，须同时给出叠层确认后的 width")
        if "maxLength" in r:
            number(r["maxLength"],1)
        if "maxVias" in r and (type(r["maxVias"]) != int or not 0 <= r["maxVias"] <= 500):
            raise ValueError("maxVias 须为非负整数，最大 500")
        r["gap"] = max(cfg["gap"], number(r["gap"],6,100))
        rules[name] = r
    assigned = set()
    for group in cfg["groups"]:
        keys(group, ("nets","pitch","endPitch","maxSkew","mode"))
        ns = group.get("nets")
        if (not isinstance(ns,list) or len(ns)<2 or not set(ns)<=names or
                len(set(ns))!=len(ns) or set(ns)&assigned):
            raise ValueError("总线或等长组含重复、未知或过少的网络")
        mode = group.get("mode")
        if mode not in ("pair","bus","match","fanout"):
            raise ValueError("组别须为 pair、bus、fanout 或 match")
        if mode=="fanout":
            number(group.get("endPitch"),6,2000)
            if any(rules[n]["class"] not in ("signal","bus") for n in ns):
                raise ValueError("转接扇出只支持普通信号或总线")
            if number(group.get("pitch"),6,2000)>group["endPitch"]:
                raise ValueError("扇出组请将小节距设置为 pitch")
        elif "endPitch" in group:
            raise ValueError("仅扇出组可指定 endPitch")
        number(group.get("maxSkew"))
        if mode!="match":
            if any("through" in rules[n] for n in ns):
                raise ValueError("严格平行组不能使用独立主干引导点")
            number(group.get("pitch"),6,2000)
            if mode=="pair" and (len(ns)!=2 or any(rules[n]["class"]!="pair" for n in ns)):
                raise ValueError("差分组须指定两根 pair 类网络")
            if len({rules[n]["width"] for n in ns})!=1:
                raise ValueError("平行线组需统一线宽")
        assigned.update(ns)
    paired = {n for g in cfg["groups"] if g["mode"]=="pair" for n in g["nets"]}
    for n,r in rules.items():
        if r["class"]=="pair" and n not in paired:
            raise ValueError(n+" 可能是差分信号，须配置 pair 组的中心距和长度容差，或显式指定其他类别")
    return rules
