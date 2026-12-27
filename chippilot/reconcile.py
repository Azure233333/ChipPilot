"""Software <-> hardware engineering reconciliation for ChipPilot v0.7.

The core question is simple: after changing a board or its pinout, does the
firmware still talk to the right pins?

Inputs are read-only:
  * a CubeMX project (``.ioc`` + generated Core sources, optionally Keil),
  * a JLCEDA Pro project opened via the local CLI, or an exported Protel
    netlist (``.net``/``.txt``).

The EDA netlist supplies ``MCU designator - pin number - net``.  The CubeMX
pin database (installed with CubeMX; read-only XML) supplies
``package position -> port pin``.  We match those two, then compare the pins
that the hardware actually uses with the pins configured in ``.ioc`` and
checked against generated code by ``project_review``.

Boundaries are important: this is pin-usage reconciliation, not electrical
verification.  See ``limitations`` in every generated report.
"""
from __future__ import annotations

import base64
import json
import os
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from . import project_review as pr

MAX_NETLIST_BYTES = 8 * 1024 * 1024


# --------------------------------------------------------------------------
# Protel netlist parser (LCEDA export)
# --------------------------------------------------------------------------

def parse_protel_netlist(text):
    """Parse a PROTEL NETLIST 2.0 text into components and nets.

    Netlist format (as exported by JLCEDA Pro):
      [ ... component key/value pairs ... ]
      ( net name
        U1-1 factory-part-1 Passive
        R1-2 ... )
    Empty values are real empty lines, so lines are preserved rather than
    filtered before parsing.
    """
    text = str(text or "").replace("\ufeff", "")
    lines = text.splitlines()
    n = len(lines)
    i = 0
    components = []
    nets = []
    while i < n:
        line = lines[i].strip()
        if line == "[":
            comp = {}
            i += 1
            while i < n:
                key = lines[i].strip()
                if key == "]":
                    i += 1
                    break
                if key in ("[", "(", ")"):
                    raise pr.ReviewError("网表器件块未结束，请检查导出文件。")
                if key == "*":
                    # Protel component blocks end with a ``*`` marker.
                    i += 1
                    continue
                if not key:
                    i += 1
                    continue
                if i + 1 >= n:
                    raise pr.ReviewError("网表器件块未结束，请检查导出文件。")
                value = lines[i + 1].strip()
                if value == "]":
                    comp.setdefault(key, "")
                    i += 2
                    break
                if key not in comp:
                    comp[key] = value
                i += 2
            else:
                raise pr.ReviewError("网表器件块未结束，请检查导出文件。")
            designator = (comp.get("DESIGNATOR") or comp.get("Designator") or "").strip()
            if designator:
                components.append({
                    "designator": designator,
                    "parttype": (comp.get("PARTTYPE") or comp.get("Device") or "").strip(),
                    "footprint": (comp.get("FOOTPRINT") or "").strip(),
                    "description": (comp.get("DESCRIPTION") or comp.get("Description") or "").strip(),
                    "fields": comp,
                })
        elif line == "(":
            i += 1
            net_name = lines[i].strip() if i < n else ""
            if not net_name or net_name in ("(", ")", "[", "]"):
                raise pr.ReviewError("网表缺少网络名，请重新导出完整网表。")
            i += 1
            pins = []
            while i < n:
                ref = lines[i].strip()
                if ref == ")":
                    i += 1
                    break
                if ref in ("(", "[", "]"):
                    raise pr.ReviewError("网表网络块未结束，请检查导出文件。")
                if ref:
                    token = ref.split()[0]
                    m = re.match(r"^(.+)-(\d+)$", token)
                    if m:
                        pins.append({"designator": m.group(1).strip(), "pin": m.group(2)})
                i += 1
            else:
                raise pr.ReviewError("网表网络块未结束，请检查导出文件。")
            nets.append({"name": net_name, "pins": pins})
        else:
            i += 1
    pin_index = defaultdict(dict)
    conflicts = set()
    for net in nets:
        for p in net["pins"]:
            ref, pin = p["designator"].upper(), p["pin"]
            if pin in pin_index[ref] and pin_index[ref][pin] != net["name"]:
                conflicts.add((ref, pin))
            else:
                pin_index[ref][pin] = net["name"]
    return {
        "components": components,
        "nets": nets,
        "pin_index": {k: dict(v) for k, v in pin_index.items()},
        "conflicts": sorted(conflicts),
    }


def _mcu_family_key(text):
    raw = re.sub(r"[^A-Z0-9]", "", str(text or "").upper())
    m = re.search(r"STM32[A-Z]\d{3}[A-Z]", raw)
    return m.group(0) if m else ""


def _netlist_mcu_candidates(netlist):
    if not netlist:
        return []
    out = []
    for comp in netlist.get("components", []):
        hay = " ".join(str(comp.get(k, "")) for k in ("parttype", "description", "footprint"))
        fam = _mcu_family_key(hay)
        if fam:
            out.append({
                "designator": comp["designator"],
                "parttype": comp.get("parttype") or comp.get("description") or "",
                "family": fam,
                "footprint": comp.get("footprint", ""),
            })
    return out


# --------------------------------------------------------------------------
# CubeMX MCU pin database (installed XML files; read-only)
# --------------------------------------------------------------------------

_PINOUT_CACHE = {}


def _cubemx_db_candidates():
    out = []
    env = os.environ.get("CHIPPILOT_CUBEMX_DB")
    if env:
        out.append(Path(env))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        out.append(Path(local) / "Programs" / "STM32CubeMX" / "db" / "mcu")
    for base in (r"C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeMX",
                 r"C:\Program Files (x86)\STMicroelectronics\STM32Cube\STM32CubeMX"):
        out.append(Path(base) / "db" / "mcu")
    return out


def _pinout_from_xml(xml_path, requested_name=""):
    stat = xml_path.stat()
    cache_key = (str(xml_path), stat.st_mtime_ns)
    if cache_key in _PINOUT_CACHE:
        return _PINOUT_CACHE[cache_key]
    import xml.etree.ElementTree as ET
    root = ET.parse(xml_path).getroot()
    attrs = root.attrib
    ref = attrs.get("RefName") or requested_name or xml_path.stem
    package = attrs.get("Package") or ""
    pins = {}
    by_base = {}
    for el in root.iter():
        if pr._local_tag(el.tag) != "Pin":
            continue
        name = (el.attrib.get("Name") or "").strip()
        pos = (el.attrib.get("Position") or "").strip()
        typ = (el.attrib.get("Type") or "").strip()
        if not name or not pos:
            continue
        m = re.match(r"^(P[A-K]\d+)", name)
        base = m.group(1) if m else ""
        row = {"name": name, "position": pos, "type": typ, "base": base}
        pins[pos] = row
        if base:
            by_base[base] = row
    result = {"mcu": ref, "package": package, "pins": pins, "by_base": by_base,
              "path": str(xml_path), "source": "CubeMX"}
    _PINOUT_CACHE[cache_key] = result
    return result


def _ref_matches(ref, part):
    """A CubeMX group such as C(8-B)Tx lists alternatives, not a range."""
    ref = ref.upper()
    if ref == part:
        return True
    chunks = re.split(r"(\([A-Z0-9]+(?:-[A-Z0-9]+)+\))", ref)
    pattern = "".join("(?:" + chunk[1:-1].replace("-", "|") + ")"
                      if i % 2 else re.escape(chunk) for i, chunk in enumerate(chunks))
    if pattern.endswith("X"):
        pattern = pattern[:-1] + "[X0-9]"
    return bool(re.fullmatch(pattern, part))


def _r1_pinout(part):
    # Only the package described by this project's bundled board data.
    if not re.fullmatch(r"STM32F103C8T[X6]", part):
        return None
    path = Path(__file__).resolve().parents[1] / "hardware" / "lqfp48.json"
    pins, by_base = {}, {}
    for name, position in json.loads(path.read_text(encoding="utf-8")).items():
        gpio = bool(re.fullmatch(r"P[A-D]\d+", name))
        row = {"name": name, "base": name if gpio else "", "position": str(position),
               "type": "I/O" if gpio else "Other"}
        pins[str(position)] = row
        if gpio:
            by_base[name] = row
    return {"mcu": "STM32F103C8Tx", "package": "LQFP48", "source": "hardware/lqfp48.json",
            "pins": pins, "by_base": by_base, "path": str(path)}


def find_cubemx_pinout(mcu_name, db_dir=None):
    """Check exact and grouped CubeMX names without opening every MCU XML."""
    part = str(mcu_name or "").strip().upper()
    if not re.fullmatch(r"STM32[A-Z0-9()\-]{4,54}", part):
        return None
    candidates = [Path(db_dir)] if db_dir else []
    candidates.extend(_cubemx_db_candidates())
    for folder in dict.fromkeys(candidates):
        if not folder.is_dir():
            continue
        direct = folder / (str(mcu_name).strip() + ".xml")
        if direct.is_file():
            result = _pinout_from_xml(direct, mcu_name)
            if _ref_matches(result["mcu"], part):
                return result
        # File names carry the RefName in a stock installation. Only open
        # matching files, plus custom XML files with non-standard names.
        files = sorted(folder.glob("*.xml"))
        for xml in files:
            stem = xml.stem.upper()
            if stem.startswith("STM32") and (stem[:9] != part[:9] or not _ref_matches(stem, part)):
                continue
            try:
                with xml.open(encoding="utf-8", errors="replace") as fh:
                    head = fh.read(2048)
            except OSError:
                continue
            m = re.search(r'RefName="([^"]+)"', head)
            if m and _ref_matches(m.group(1), part):
                return _pinout_from_xml(xml, m.group(1))
    return _r1_pinout(part)


def _package(value):
    m = re.search(r"(LQFP|TQFP|UFQFPN|UFBGA|TFBGA|WLCSP)[\s_-]*(\d+)", (value or "").upper())
    return "".join(m.groups()) if m else ""


_MAINH_TEXT = {
    "ok": "main.h 已对应",
    "mismatch": "main.h 引脚/端口不一致",
    "missing": "main.h 缺少宏",
    "label-invalid": "标签不是合法标识符",
    "no-label": "未设 User Label",
    "no-file": "未找到 main.h",
}
_GPIO_TEXT = {
    "ok": "gpio.c 初始化一致",
    "missing": "gpio.c 缺少初始化",
    "mode-mismatch": "gpio.c 方向不一致",
    "pull-mismatch": "gpio.c 上下拉不一致",
    "no-file": "未找到 gpio.c",
    "unparsed": "gpio.c 无法解析初始化",
    "not-gpio": "",
}


def _norm_name(text):
    return "".join(c for c in str(text or "").casefold() if c.isalnum())


def _name_relation(label, net):
    """Whether a label and a net name look like the same signal (hint only)."""
    a, b = _norm_name(label), _norm_name(net)
    return not a or not b or a == b


def _pin_sort_key(base, position=""):
    m = re.match(r"^P([A-K])(\d+)$", base or "")
    if m:
        return (ord(m.group(1)) - ord("A")) * 100 + int(m.group(2))
    try:
        return 900 + int(position)
    except (TypeError, ValueError):
        return 9999


def reconcile_reports(sw_report, hw_report, netlist=None, pinout=None, hardware_mcu=None,
                      mcu_designator=None, hardware_board=""):
    """Build a combined reconciliation report from already-parsed pieces.

    Pure function so it can be tested without launching the EDA editor.
    """
    issues = list(sw_report.get("issues") or [])
    sw_pins = (sw_report.get("extra") or {}).get("pinTable") or []
    sw_by_base = {}
    for row in sw_pins:
        sw_by_base.setdefault(row.get("pinBase") or row.get("pin", ""), row)
    mcu_name = (sw_report.get("stats") or {}).get("mcu") or ""
    sw_family = _mcu_family_key(mcu_name)

    cross_issues = []
    cross = {
        "available": False,
        "hardware_mcu": hardware_mcu or "",
        "hardware_mcu_designator": "",
        "hardware_board": hardware_board or "",
        "software_mcu": mcu_name,
        "pinout": "",
        "hardware_nets": 0,
        "hardware_components": 0,
    }
    table = []
    hw_by_base = {}
    missing_netlist = netlist is None or not netlist.get("nets")
    if not missing_netlist:
        cross["hardware_components"] = len(netlist.get("components") or [])
        cross["hardware_nets"] = len(netlist.get("nets") or [])
    candidates = _netlist_mcu_candidates(netlist)
    wanted = (mcu_designator or "").strip().upper()
    cross["mcu_candidates"] = [c["designator"] for c in candidates]
    matching = [c for c in candidates if sw_family and c["family"] == sw_family]
    options = ([c for c in candidates if c["designator"].upper() == wanted]
               if wanted else matching or candidates)
    chosen = options[0] if len(options) == 1 else None
    if chosen:
        cross.update(hardware_mcu=chosen["parttype"] or chosen["family"],
                     hardware_mcu_designator=chosen["designator"],
                     hardware_mcu_family=chosen["family"], hardware_mcu_part=chosen["parttype"])
    package = _package((sw_report.get("stats") or {}).get("package"))
    footprint = _package(chosen.get("footprint")) if chosen else ""
    lib_package = _package((pinout or {}).get("package"))
    conflicts = [pin for ref, pin in (netlist or {}).get("conflicts", [])
                 if chosen and ref == chosen["designator"].upper()]

    if missing_netlist:
        cross_issues.append(pr._issue(
            "info", "cross-no-netlist", "没有可用的 EDA 网络表，未做引脚级对账",
            "这份硬件文件没有原理图网表（例如 PCB-only 的 .epro2，或导出时没有网络）。" +
            ("已找到 STM32 器件，但没有网络可核对。" if candidates else ""),
            suggestion="请在嘉立创EDA 中保存含原理图的 .eprj2/.eprj3 副本，或从原理图导出 Protel 网表（.net）后导入。",
        ))
    elif wanted and not options:
        cross_issues.append(pr._issue(
            "error", "cross-designator-not-found", "指定的主控位号不存在",
            f"网表中未找到 STM32 位号 {wanted}，本次没有自动改选其他器件。",
            evidence="、".join(cross["mcu_candidates"]), suggestion="核对原理图位号后重新对账。"))
    elif len(options) > 1:
        cross_issues.append(pr._issue(
            "warning", "cross-mcu-ambiguous", "多个主控可能对应当前工程",
            "请在第二步填写要核对的 MCU 位号后重试。",
            evidence="、".join(c["designator"] for c in options)))
    elif not chosen:
        cross_issues.append(pr._issue(
            "warning", "cross-no-mcu", "网表里没有自动识别到 STM32 主控",
            "硬件网表已解析，但器件型号/描述中没有找到 STM32。自动对账需要确定哪个器件是 MCU。",
            suggestion="确认网表来自含 STM32 主控的原理图；若主控是其它厂商 MCU，当前版本只支持 STM32 的 CubeMX 引脚库。",
        ))
    elif sw_family and chosen["family"] != sw_family:
        cross_issues.append(pr._issue(
            "error", "cross-mcu-mismatch", "EDA 主控系列与 .ioc MCU 不一致",
            f"{chosen['designator']} 为 {chosen['parttype']}，.ioc 为 {mcu_name}。已停止套用软件侧封装。",
            suggestion="核对工程版本和主控型号。"))
    elif len({v for v in (package, footprint, lib_package) if v}) > 1:
        cross_issues.append(pr._issue(
            "error", "cross-package-mismatch", "主控封装不一致，无法对照脚号",
            f".ioc {package or '未知'}，网表 {footprint or '未知'}，引脚库 {lib_package or '未知'}。"))
    elif conflicts:
        cross_issues.append(pr._issue(
            "error", "cross-pin-conflict", "主控同一脚号出现在多个网络",
            "网表的引脚归属冲突，暂停自动对账。", evidence="、".join(conflicts[:20])))
    elif pinout is None:
        cross_issues.append(pr._issue(
            "warning", "cross-no-pinout", "没有找到对应的 CubeMX 引脚库",
            f"软件工程 MCU 为 {mcu_name or '未知'}；本机未在 CubeMX 安装目录中找到可用于把封装脚号映射到端口名的 MCU 引脚库。",
            suggestion="确认本机已安装 STM32CubeMX，或设置环境变量 CHIPPILOT_CUBEMX_DB 指向其 db/mcu 目录；也可以先只做软件自洽对账。",
        ))
    else:
        cross["available"] = True
        cross["pinout"] = pinout.get("mcu") or ""
        cross["pinout_package"] = pinout.get("package") or ""
        cross["pinout_source"] = pinout.get("source", "CubeMX")
        net_by_name = {n["name"]: n for n in netlist.get("nets", [])}
        mcu_pin_map = netlist.get("pin_index", {}).get(chosen["designator"].upper(), {})
        unmapped = []
        for pin_no, net_name in sorted(mcu_pin_map.items(), key=lambda kv: (len(kv[0]), kv[0])):
            pos = pinout.get("pins", {}).get(str(pin_no))
            if not pos:
                unmapped.append(str(pin_no))
                continue
            if pos.get("type") != "I/O" or not pos.get("base"):
                continue
            base = pos["base"]
            if base in hw_by_base:
                continue
            net_obj = net_by_name.get(net_name) or {"pins": []}
            others = sum(1 for p in net_obj.get("pins", []) if str(p.get("designator", "")).upper() != chosen["designator"].upper())
            hw_by_base[base] = {
                "net": net_name, "pinNo": str(pin_no), "pinName": pos.get("name") or base,
                "otherPins": others, "position": str(pin_no),
            }
        hw_io_pin_count = len(hw_by_base) + len(unmapped)
        if unmapped:
            cross_issues.append(pr._issue(
                "warning", "cross-unmapped-pins", "部分主控引脚号无法映射到 CubeMX 封装位置",
                f"{chosen['designator']} 在网表里有 {len(unmapped)} 个引脚号无法在 CubeMX 引脚库中定位（符号引脚号可能不是封装脚号，或引脚库不完整）。",
                evidence="、".join(unmapped[:20]) + ("…" if len(unmapped) > 20 else ""),
                suggestion="确认 EDA 主控符号的引脚号是否等于封装管脚号；若不相等，本工具自动映射不可靠，请用引脚映射表人工核对，或改用含标准 MCU 符号的工程。",
            ))
        if hw_io_pin_count and len(hw_by_base) < hw_io_pin_count * 0.5:
            cross_issues.append(pr._issue(
                "warning", "cross-low-map-rate", "主控引脚自动映射率偏低，对账结果可能不完整",
                f"网表中主控 {chosen['designator']} 的 I/O 引脚共 {hw_io_pin_count} 个，只成功映射了 {len(hw_by_base)} 个。",
                suggestion="请人工确认 EDA 符号引脚号与 LQFP 封装位置是否一致；如不一致，本次引脚级结果仅作参考。",
            ))

        if not hw_by_base:
            cross["available"] = False
            cross_issues.append(pr._issue(
                "warning", "cross-no-mapped-io", "没有可对照的主控 I/O",
                "只找到供电或无法映射的脚号，不能判定软件引脚是否漏接。"))

    if cross["available"]:
        # --- compare pin usage -------------------------------------------
        unconfigured = []
        for base, conn in hw_by_base.items():
            swrow = sw_by_base.get(base)
            configured = bool(swrow and (swrow.get("signal") or swrow.get("label")))
            if not configured:
                unconfigured.append(f"{base}（脚{conn['position']}，网络 {conn['net']}）")
        sw_expected = []
        for base, row in sw_by_base.items():
            sig = row.get("signal") or ""
            if base.startswith("VP_") or sig.startswith(("SYS_", "RCC_")):
                continue  # debug / oscillator pins: hardware may be handled differently
            if sig or row.get("label"):
                sw_expected.append(base)
        unconnected = [b for b in sw_expected if b not in hw_by_base]

        if unconfigured:
            cross_issues.append(pr._issue(
                "warning", "cross-pin-unconfigured", "硬件接线的 MCU 引脚在 CubeMX .ioc 中未配置",
                f"EDA 网表里 {len(unconfigured)} 个主控 I/O 引脚接了网络，但 .ioc 没有配置对应引脚（可能漏配、复用功能不匹配或工程版本旧）。",
                evidence="、".join(unconfigured[:14]) + ("…" if len(unconfigured) > 14 else ""),
                suggestion="在 CubeMX 的 Pinout 中核对上述引脚（配置为所需 GPIO/外设），重新生成代码后再对账；若该网络并非实际使用或符号引脚号不对应，请先核实网表。",
            ))
        if unconnected:
            ev = []
            for base in unconnected[:14]:
                row = sw_by_base[base]
                ev.append(f"{base}（{row.get('label') or row.get('signal') or '已配置'}，.ioc 脚）")
            cross_issues.append(pr._issue(
                "warning", "cross-pin-unconnected", "CubeMX .ioc 配置的引脚在 EDA 网表中没有连接",
                f"有 {len(unconnected)} 个 .ioc 中配置了 GPIO/外设信号的引脚，在 EDA 网表里没有接到任何网络。",
                evidence="、".join(ev) + ("…" if len(unconnected) > 14 else ""),
                suggestion="确认是漏画连线/漏接网络，还是有意预留（未使用/测试点）；若为旧电路或旧符号，同步更新 EDA 工程与 .ioc。",
            ))
        matched = sum(1 for b in sw_expected if b in hw_by_base)
        cross.update({
            "matched_pins": matched,
            "expected_pins": len(sw_expected),
            "unconfigured_pins": len(unconfigured),
            "unconnected_pins": len(unconnected),
            "unmapped_mcu_pins": len(unmapped),
            "connected_io_pins": len(hw_by_base),
        })
        if matched and not unconfigured and not unconnected and not unmapped:
            cross_issues.append(pr._issue(
                "info", "cross-pin-ok", "引脚级对账未发现“已接线未配置 / 已配置未接线”",
                f"主控 {chosen['designator']}：硬件已接网络且 .ioc 已配置的引脚 {matched} 个；自动映射成功 {len(hw_by_base)} 个，未发现未配置或未连接。",
                suggestion="继续人工确认网络名/标签含义、外设复用和电气参数；并查看软件侧 main.h / gpio.c 对账结果。",
            ))

    # --- unified pin table for the UI ------------------------------------
    all_bases = set(sw_by_base) | set(hw_by_base)
    if pinout is None or (missing_netlist and not hw_by_base):
        # only software pins when no hardware mapping exists
        all_bases = set(sw_by_base) if pinout is None or missing_netlist else all_bases
    rows = []
    for base in all_bases:
        sw = sw_by_base.get(base, {})
        hw = hw_by_base.get(base)
        sig = sw.get("signal") or ""
        lab = sw.get("label") or ""
        configured = bool(sig or lab)
        if base.startswith("VP_") or sig.startswith(("SYS_", "RCC_")):
            status, status_text = "skipped", "虚拟、调试或时钟脚，不计入覆盖"
        elif hw and configured:
            status, status_text = "matched", "硬件网络 + .ioc 已对应"
            if lab and hw.get("net") and not _name_relation(lab, hw["net"]):
                status = "name-diff"
                status_text = "已连接；网络名与标签不同，需人工确认"
        elif hw and not configured:
            status, status_text = "net-unconfigured", ".ioc 未配置该引脚"
        elif not hw and configured:
            if missing_netlist or not cross.get("available"):
                status, status_text = "no-compare", "缺少可对照的硬件网表/引脚库"
            elif base.startswith("VP_") or sig.startswith(("SYS_", "RCC_")):
                status, status_text = "skipped", "调试/时钟脚不参与自动判断"
            else:
                status, status_text = "net-unconnected", "EDA 网表未连接该 .ioc 引脚"
        else:
            status, status_text = "skipped", "未比较"
        rows.append({
            "pin": base,
            "pinName": (sw.get("pin") if sw else base),
            "position": (hw or {}).get("position") or (pinout or {}).get("by_base", {}).get(base, {}).get("position", ""),
            "signal": sig, "label": lab,
            "net": (hw or {}).get("net", ""),
            "netPins": (hw or {}).get("otherPins", 0) + (1 if hw else 0),
            "mainh": sw.get("mainh", ""), "gpio": sw.get("gpio", ""),
            "mainhText": _MAINH_TEXT.get(sw.get("mainh", ""), ""),
            "gpioText": _GPIO_TEXT.get(sw.get("gpio", ""), "").replace("gpio.c", sw.get("initFile") or "gpio.c"),
            "status": status, "statusText": status_text,
            "nameHint": bool(hw and lab and hw.get("net") and not _name_relation(lab, hw["net"])),
        })
    rows.sort(key=lambda r: (_pin_sort_key(r["pin"], str(r.get("position") or "")), r["pin"]))
    cross["pin_rows"] = len(rows)
    cross["name_diffs"] = sum(r["status"] == "name-diff" for r in rows)
    if cross["name_diffs"]:
        cross_issues.append(pr._issue(
            "info", "cross-name-diff", "部分网络名与标签不同",
            "引脚已覆盖，信号含义需要人工核实。",
            evidence="、".join(r["pin"] for r in rows if r["status"] == "name-diff")))


    issues.extend(hw_report.get("issues") or [])
    issues.extend(cross_issues)
    stats = {
        "software_mcu": mcu_name,
        "hardware_mcu": cross.get("hardware_mcu", ""),
        "hardware_mcu_designator": cross.get("hardware_mcu_designator", ""),
        "hardware_board": hardware_board,
        "hardware_nets": cross.get("hardware_nets", 0),
        "hardware_components": cross.get("hardware_components", 0),
        "pin_rows": len(rows),
        "matched_pins": cross.get("matched_pins", 0),
        "expected_pins": cross.get("expected_pins", 0),
        "unconfigured_pins": cross.get("unconfigured_pins", 0),
        "unconnected_pins": cross.get("unconnected_pins", 0),
        "source_files": (sw_report.get("stats") or {}).get("source_files", 0),
        "code_lines": (sw_report.get("stats") or {}).get("code_lines", 0),
        "gpio_init_blocks": (sw_report.get("stats") or {}).get("gpio_init_blocks", 0),
        "keil_device": (sw_report.get("stats") or {}).get("keil_device", ""),
    }
    title = f"工程对账：{sw_report.get('title') or '软件工程'} ↔ {hw_report.get('title') or '硬件工程'}"
    notes = [
        "只读核对 CubeMX .ioc、生成代码、Keil 工程与 EDA 网表的引脚对应关系。",
        f"硬件主控：{cross.get('hardware_mcu_designator') or '未识别'}" +
        (f"（{cross.get('hardware_mcu')}，封装 {pinout.get('package') if pinout else '?'}）" if cross.get("hardware_mcu") else ""),
    ]
    if cross.get("pinout_source"):
        notes.append("封装映射来源为 " + cross["pinout_source"] + "，覆盖数只表示两边均出现该脚。")
    notes.extend((sw_report.get("notes") or [])[:1])
    notes.extend((hw_report.get("notes") or [])[:1])
    limitations = [
        "引脚级对账按封装位置把 EDA 网表的符号引脚号映射到端口名。若符号与封装编号不同，请人工核对引脚。",
        "只检查“硬件接了网络但 .ioc 未配置 / .ioc 配置了但网表未连接”以及软件侧 main.h、gpio.c 的一致性；不验证复用功能 AF、电气参数、外围器件选型和实际性能。",
        "网络名与 User Label 不同不代表错误（已作为表格提示）；SYS 调试与 RCC 时钟引脚不参与自动未连接判断。",
        "EDA 网表来自原理图导出（若无原理图网表则退回 PCB 网表）；同系列有多个候选主控时须指定位号。多板卡工程请核对板卡名称。",
        "软件工程与硬件工程必须来自同一版硬件/同一块板；否则对账发现的不一致可能是版本混用。",
    ]
    limitations.extend((sw_report.get("limitations") or [])[:2])
    limitations.extend((hw_report.get("limitations") or [])[:1])
    path_text = f"{sw_report.get('path', '')} ↔ {hw_report.get('path', '')}"
    report = pr._report("reconcile", title, path_text, issues, stats,
                        notes=notes, limitations=limitations,
                        extra={
                            "software": {"title": sw_report.get("title"), "kind": sw_report.get("kind"),
                                         "summary": sw_report.get("summary"), "path": sw_report.get("path")},
                            "hardware": {"title": hw_report.get("title"), "kind": hw_report.get("kind"),
                                         "summary": hw_report.get("summary"), "path": hw_report.get("path")},
                            "pinTable": rows,
                            "cross": cross,
                            "sources": {"software": sw_report.get("path"), "hardware": hw_report.get("path")},
                        })
    # Add pin-level stats to context so the AI can reason about coverage.
    for key in ("hardware_mcu", "software_mcu", "hardware_nets", "matched_pins", "expected_pins",
                "unconfigured_pins", "unconnected_pins"):
        if key in stats:
            report["context"]["stats"][key] = stats[key]
    if cross.get("hardware_mcu_designator"):
        report["context"]["stats"]["hardware_mcu_designator"] = cross["hardware_mcu_designator"]
    return report


# --------------------------------------------------------------------------
# Orchestration: read software + hardware sources, then reconcile
# --------------------------------------------------------------------------

def _minimal_netlist_report(text, source_label):
    if len(text.encode("utf-8")) > MAX_NETLIST_BYTES:
        raise pr.ReviewError("网表文件超过 8 MB。")
    parsed = parse_protel_netlist(text)
    if not parsed["nets"]:
        raise pr.ReviewError("网表里没有解析到网络（可能需要 PROTEL NETLIST 2.0 格式的 .net 文件）。")
    stats = {"components": len(parsed["components"]), "nets": len(parsed["nets"])}
    issues = [pr._issue("info", "netlist-imported", "已导入 Protel 网表",
                        f"解析到 {stats['components']} 个器件、{stats['nets']} 个网络；只用于引脚级对账，没有运行 EDA DRC。",
                        suggestion="需要 DRC/BOM 时，请在嘉立创EDA 中打开工程并运行 DRC，或保存 .eprj2/.eprj3 副本后走本机 LCEDA CLI。")]
    return pr._report("eda_netlist", source_label, source_label, issues, stats,
                      notes=[f"网表文件：{source_label}；未运行 EDA DRC/ERC。"],
                      limitations=["直接导入的网表不包含工程 DRC/BOM 结果；不能验证线宽/铜距/制造规则。"],
                      extra={"source": "netlist"}), parsed


def example_reports():
    """Build portable, path-free examples with the same production parsers."""
    root = Path(__file__).resolve().parents[1] / "examples" / "reconcile"
    sw = pr.review_cubemx(root / "firmware" / "Loopback.ioc")
    sw["path"] = "firmware/Loopback.ioc"
    pinout = _r1_pinout(sw["stats"]["mcu"].upper())
    reports = {}
    for name in ("original", "rerouted"):
        path = root / (name + ".net")
        hw, netlist = _minimal_netlist_report(path.read_text(encoding="utf-8"), path.name)
        report = reconcile_reports(sw, hw, netlist, pinout)
        report["title"] = "教学示例 · " + report["title"]
        reports[name] = report
    return reports


def _decode_netlist_bytes(raw):
    if len(raw) > MAX_NETLIST_BYTES:
        raise pr.ReviewError("网表文件超过 8 MB。")
    codecs = ("utf-16",) if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig", "gb18030")
    for codec in codecs:
        try:
            return raw.decode(codec)
        except UnicodeError:
            pass
    raise pr.ReviewError("网表编码无法识别，请导出为 UTF-8。")


def _decode_netlist_file(item):
    if not isinstance(item, dict):
        raise pr.ReviewError("网表文件格式不正确。")
    data = item.get("data")
    if not isinstance(data, str):
        raise pr.ReviewError("网表文件内容为空或格式不正确。")
    enc = str(item.get("encoding") or "utf-8").lower()
    if enc == "base64":
        try:
            raw = base64.b64decode(data, validate=True)
        except Exception:
            raise pr.ReviewError("网表文件 base64 解码失败。") from None
        return _decode_netlist_bytes(raw)
    return data


def _software_report(software):
    if isinstance(software, str):
        software = {"path": software}
    if not isinstance(software, dict):
        raise pr.ReviewError("软件工程参数格式不正确。")
    if software.get("files"):
        report = pr.review_upload(software["files"], name=software.get("name") or "导入软件工程")
    elif software.get("path"):
        report = pr.review_project(software["path"])
    else:
        raise pr.ReviewError("请提供软件工程：CubeMX .ioc / 工程目录 / 文件导入。")
    if report.get("kind") != "cubemx":
        raise pr.ReviewError("对账软件侧需要 CubeMX 工程（.ioc + Core 源码/Keil）；请先审阅软件工程，再添加 EDA 网表或工程。")
    return report


def _hardware_report(hardware, lceda_exe=None):
    """Return (report, netlist_dict_or_None, board_name)."""
    if isinstance(hardware, str):
        hardware = {"path": hardware}
    if not isinstance(hardware, dict):
        raise pr.ReviewError("硬件工程参数格式不正确。")
    if hardware.get("netlistFiles"):
        files = hardware["netlistFiles"]
        if not isinstance(files, list) or not files:
            raise pr.ReviewError("网表文件为空。")
        item = files[0]
        text = _decode_netlist_file(item)
        label = str(item.get("path") or "导入网表")
        report, parsed = _minimal_netlist_report(text, label)
        return report, parsed, label
    if hardware.get("netlist"):
        text = str(hardware["netlist"])
        label = hardware.get("name") or "导入网表"
        report, parsed = _minimal_netlist_report(text, label)
        return report, parsed, label
    path = hardware.get("path")
    if not path:
        raise pr.ReviewError("请提供嘉立创EDA 工程路径，或导出的 Protel 网表（.net）。")
    p = Path(str(path)).expanduser()
    if not p.exists():
        raise pr.ReviewError("找不到硬件工程路径：" + str(path))
    suffix = p.suffix.lower()
    if suffix in (".eprj2", ".eprj3", ".eprj"):
        value = pr._extract_lceda_value(p, lceda_exe)
        report = pr._lceda_report_from_value(value, p)
        board = None
        for b in value.get("boards") or []:
            if (b.get("netText") or "").strip():
                board = b
                break
        if board is None:
            for b in value.get("boards") or []:
                if (b.get("pcbNetText") or "").strip():
                    board = b
                    break
        if board is None:
            return report, None, ""
        text = board.get("netText") or board.get("pcbNetText") or ""
        return report, parse_protel_netlist(text), str(board.get("board") or "")
    if suffix == ".epro2":
        report = pr.review_epro2(p)
        return report, None, ""
    if suffix in (".net", ".txt", ".netlist"):
        if p.stat().st_size > MAX_NETLIST_BYTES:
            raise pr.ReviewError("网表文件超过 8 MB。")
        text = _decode_netlist_bytes(p.read_bytes())
        report, parsed = _minimal_netlist_report(text, p.name)
        return report, parsed, ""
    raise pr.ReviewError("不支持的硬件工程格式：%s。请用嘉立创EDA .eprj2/.eprj3、.epro2 或 Protel 网表 .net。" % suffix)


def reconcile(software, hardware, lceda_exe=None, mcu_designator=None):
    """Run software review, hardware review, and pin-level reconciliation."""
    sw_report = _software_report(software)
    hw_report, netlist, board_name = _hardware_report(hardware, lceda_exe=lceda_exe)
    mcu_name = (sw_report.get("stats") or {}).get("mcu") or ""
    pinout = find_cubemx_pinout(mcu_name) if _netlist_mcu_candidates(netlist) else None
    return reconcile_reports(sw_report, hw_report, netlist=netlist, pinout=pinout,
                             mcu_designator=mcu_designator,
                             hardware_board=board_name)
