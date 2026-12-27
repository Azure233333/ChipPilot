"""Read-only engineering project review for ChipPilot.

Supported inputs:
  * STM32CubeMX ``.ioc`` files, optionally with generated ``Core/Inc/main.h``
    and source files in the same project directory;
  * JLCEDA Pro (嘉立创EDA专业版) ``.epro2`` archives, parsed directly;
  * JLCEDA Pro ``.eprj2`` / ``.eprj3`` projects, opened through the installed
    LCEDA desktop CLI (headless, on a temporary copy) to run the editor's
    schematic/PCB DRC and export BOM + Protel netlist.

Nothing here edits a project, exports into it, or claims to replace the EDA
DRC, CubeMX code generation, a compiler, or a real hardware test.  The
findings are static review hints; confirm every one in the source tools.
"""
from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

from . import lceda

MAX_ISSUES = 80
REVIEW_TIMEOUT = 180


class ReviewError(RuntimeError):
    """User-readable failure while reading a project."""


def _issue(severity, code, title, detail, evidence="", suggestion=""):
    return {
        "severity": severity,
        "code": code,
        "title": title,
        "detail": str(detail or "")[:700],
        "evidence": str(evidence or "")[:700],
        "suggestion": str(suggestion or "")[:500],
    }


def _summary(issues):
    counts = Counter(i["severity"] for i in issues)
    return {
        "errors": counts.get("error", 0),
        "warnings": counts.get("warning", 0),
        "infos": counts.get("info", 0),
        "total": len(issues),
    }


def _report(kind, title, path, issues, stats, notes=None, limitations=None, extra=None):
    order = {"error": 0, "warning": 1, "info": 2}
    issues = sorted(issues, key=lambda i: order.get(i["severity"], 9))[:MAX_ISSUES]
    summary = _summary(issues)
    context_issues = [
        {"severity": i["severity"], "code": i["code"], "title": i["title"], "detail": i["detail"][:240]}
        for i in issues[:12]
    ]
    context_stats = {}
    for key in ("mcu", "package", "pins", "components", "missing_designators",
                "duplicate_designator_groups", "named_nets", "sch_drc", "pcb_drc",
                "bom_rows", "layer_count", "source_files", "code_lines", "keil_device",
                "gpio_init_blocks", "gpio_expected", "keil_missing_sources"):
        if key in stats:
            context_stats[key] = stats[key]
    return {
        "kind": kind,
        "title": title,
        "path": str(path),
        "summary": summary,
        "issues": issues,
        "stats": stats,
        "extra": extra or {},
        "notes": notes or [],
        "limitations": limitations or [],
        "context": {
            "kind": kind,
            "title": title,
            "summary": summary,
            "issues": context_issues,
            "stats": context_stats,
        },
    }


# --------------------------------------------------------------------------
# STM32CubeMX .ioc
# --------------------------------------------------------------------------

def _read_ioc(path: Path):
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    fields = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        fields[key.strip()] = value.strip()
    return fields


def _pin_field(fields, pin, suffix):
    for name in (pin, pin.split("-")[0]):
        value = fields.get(name + "." + suffix)
        if value is not None:
            return value
    return ""


def _find_project_file(root: Path, candidates):
    for rel in candidates:
        p = root / rel
        if p.is_file():
            return p
    return None


def _parse_main_h(text):
    text = _strip_c_comments(text)
    pins = {}
    ports = {}
    for match in re.finditer(r"#\s*define\s+([A-Za-z_]\w*?)_Pin\s+GPIO_PIN_(\d+)\b", text):
        pins[match.group(1)] = int(match.group(2))
    for match in re.finditer(r"#\s*define\s+([A-Za-z_]\w*?)_GPIO_Port\s+GPIO([A-K])\b", text):
        ports[match.group(1)] = match.group(2)
    return {label: {"pin": pins.get(label), "port": ports.get(label)} for label in set(pins) | set(ports)}


def _peripheral_pair_issues(signals):
    issues = []
    groups = defaultdict(dict)
    patterns = [
        ("i2c", r"^(I2C\d+)_(SCL|SDA)$"),
        ("uart", r"^(US?ART\d+)_(TX|RX)$"),
        ("spi", r"^(SPI\d+)_(SCK|MISO|MOSI|NSS)$"),
        ("can", r"^(CAN\d*)_(TX|RX)$"),
        ("usb", r"^(USB_(?:OTG_FS|OTG_HS|FS|HS)?)_?(DM|DP)$"),
    ]
    for signal in signals:
        for kind, pattern in patterns:
            m = re.match(pattern, signal)
            if m:
                groups[(kind, m.group(1))][m.group(2)] = signal
                break
    for (kind, name), parts in sorted(groups.items()):
        if kind == "i2c":
            if "SCL" in parts and "SDA" not in parts:
                issues.append(_issue("warning", "i2c-pair", "I2C 只配置了 SCL",
                                     f"{name} 有 SCL（{parts['SCL']}）但没有 SDA 信号；I²C 通常需要两根线。",
                                     suggestion="检查是否漏配 SDA，或确认该接口是否只是预留时钟/其他功能。"))
            elif "SDA" in parts and "SCL" not in parts:
                issues.append(_issue("warning", "i2c-pair", "I2C 只配置了 SDA",
                                     f"{name} 有 SDA（{parts['SDA']}）但没有 SCL 信号；I²C 通常需要两根线。",
                                     suggestion="检查是否漏配 SCL，或确认是否为非标准用法。"))
        elif kind == "uart":
            if "TX" in parts and "RX" not in parts:
                issues.append(_issue("warning", "uart-pair", "UART 只配置了 TX（没有 RX）",
                                     f"{name} 只有 {parts['TX']}，未看到 RX；若只做单向发送可以忽略。",
                                     suggestion="如果还需要接收，请补充 RX 引脚；若只发送，请确认这是刻意设计。"))
            elif "RX" in parts and "TX" not in parts:
                issues.append(_issue("warning", "uart-pair", "UART 只配置了 RX（没有 TX）",
                                     f"{name} 只有 {parts['RX']}，未看到 TX；若只做单向接收可以忽略。",
                                     suggestion="如果还需要发送，请补充 TX 引脚。"))
        elif kind == "spi":
            if not "SCK" in parts:
                issues.append(_issue("warning", "spi-pair", "SPI 缺少 SCK",
                                     f"{name} 已分配 {', '.join(parts.values())}，但未看到 SCK。",
                                     suggestion="检查时钟脚是否漏配，或确认是否只是借用 SPI 的某个信号名做 GPIO。"))
            elif not ("MISO" in parts or "MOSI" in parts):
                issues.append(_issue("warning", "spi-pair", "SPI 只有时钟",
                                     f"{name} 只有 SCK（{parts['SCK']}），未看到 MISO/MOSI。",
                                     suggestion="确认 SPI 数据线是否漏配，或是否仅使用时钟做同步。"))
        elif kind == "can":
            if ("TX" in parts) != ("RX" in parts):
                issues.append(_issue("warning", "can-pair", "CAN 只配置了一个方向",
                                     f"{name} 已分配 {', '.join(parts.values())}；CAN 通常需要 TX 与 RX 成对。",
                                     suggestion="确认另一根信号是否漏配；如用外部收发器/单向监听请核实。"))
        elif kind == "usb":
            if ("DM" in parts) != ("DP" in parts):
                issues.append(_issue("warning", "usb-pair", "USB 只配置了 D+ 或 D- 之一",
                                     f"{name} 已分配 {', '.join(parts.values())}；USB 需要 D+ 与 D- 成对。",
                                     suggestion="检查另一根线是否漏配；若 USB 未使用可不配置。"))
    return issues


def _strip_c_comments(text):
    text = re.sub(r"/\*.*?\*/", " ", text or "", flags=re.S)
    text = re.sub(r"//[^\n]*", " ", text)
    return text


def _parse_gpio_c_blocks(text, macros=None):
    """Resolve CubeMX numeric and label macros. Unknown expressions are never evaluated."""
    clean = _strip_c_comments(text)
    macros = macros or {}
    states, blocks = {}, []
    pattern = re.compile(
        r"\bGPIO_InitTypeDef\s+(\w+)\s*(?:=\s*\{[^}]*\})?\s*;"
        r"|\b(\w+)\s*\.\s*(Pin|Mode|Pull)\s*=\s*([^;]+);"
        r"|\bHAL_GPIO_Init\s*\(\s*(\w+)\s*,\s*&?\s*(\w+)\s*\)",
        re.S,
    )
    for match in pattern.finditer(clean):
        declared, name, field, expression, port_token, variable = match.groups()
        if declared:
            states[declared] = {}
        elif name:
            state = states.setdefault(name, {})
            if field == "Pin":
                pins = []
                for term in expression.split("|"):
                    token = term.strip("() \r\n\t")
                    literal = re.fullmatch(r"GPIO_PIN_(\d+)", token)
                    if literal:
                        pins.append(int(literal.group(1)))
                    elif token.endswith("_Pin"):
                        number = macros.get(token[:-4], {}).get("pin")
                        if number is not None:
                            pins.append(number)
                state["pins"] = pins
            else:
                state[field.lower()] = " ".join(expression.split())
        else:
            port = re.fullmatch(r"GPIO([A-K])", port_token)
            letter = port.group(1) if port else None
            if port_token.endswith("_GPIO_Port"):
                letter = macros.get(port_token[:-10], {}).get("port")
            state = states.get(variable, {})
            if letter and state.get("pins"):
                blocks.append({"port": letter, "pins": list(state["pins"]),
                               "mode": state.get("mode", ""), "pull": state.get("pull", "")})
    return blocks


def _norm_pull(value):
    s = str(value or "").upper()
    if "PULLUP" in s or "PULL_UP" in s:
        return "PULLUP"
    if "PULLDOWN" in s or "PULL_DOWN" in s:
        return "PULLDOWN"
    if "NOPULL" in s or "NO_PULL" in s:
        return "NOPULL"
    return ""


def _expected_gpio_mode(signal):
    signal = str(signal or "")
    if signal.startswith("GPIO_Output"):
        return "OUTPUT"
    if signal.startswith("GPIO_Input"):
        return "INPUT"
    if signal.startswith("GPIO_Analog"):
        return "ANALOG"
    return None


def _local_tag(tag):
    return str(tag or "").split("}")[-1]


def _parse_keil_project(path):
    tree = ET.parse(path)
    root = tree.getroot()
    out = {"devices": [], "targets": [], "files": [], "includes": [], "toolchain": ""}
    for el in root.iter():
        tag = _local_tag(el.tag)
        text = (el.text or "").strip()
        if tag == "Device" and text:
            out["devices"].append(text)
        elif tag == "TargetName" and text:
            out["targets"].append(text)
        elif tag == "FilePath" and text:
            out["files"].append(text)
        elif tag == "IncludePath" and text:
            out["includes"].append(text)
        elif tag in ("pCCUsed", "uAC6") and text and not out["toolchain"]:
            out["toolchain"] = tag + "=" + text
    return out


def _find_keil_project(root):
    candidates = []
    for pattern in ("*.uvprojx", "*.uvproj", "MDK-ARM/*.uvprojx", "MDK-ARM/*.uvproj",
                    "*/MDK-ARM/*.uvprojx", "*/MDK-ARM/*.uvproj"):
        candidates.extend(sorted(root.glob(pattern)))
    candidates = [p for p in candidates if p.is_file()]
    return candidates[0] if candidates else None


def _software_checks(root, fields, pins, signals, labels, mcu, main_c, gpio_c, blocks):
    """Software-side cross checks: Keil project, generated main.c/gpio.c."""
    issues = []
    stats = {"source_files": 0, "code_lines": 0, "keil_project": "", "keil_device": "",
             "keil_target": "", "keil_missing_sources": 0, "gpio_init_blocks": 0}
    # Application source footprint (skip vendor libraries / build outputs).
    skip_parts = {"Drivers", "Middlewares", "RTE", "Objects", "Listings", "Debug", "build",
                  ".git", ".vscode", "node_modules"}
    app_files = []
    candidates = []
    if (root / "Core").is_dir():
        candidates.extend((root / "Core").rglob("*"))
    for ext in ("*.c", "*.h"):
        candidates.extend(root.glob(ext))
    for sub in ("Src", "Inc", "src", "inc"):
        if (root / sub).is_dir():
            candidates.extend((root / sub).rglob("*"))
    seen = set()
    for p in candidates:
        if not p.is_file() or p.suffix.lower() not in (".c", ".h", ".s", ".S"):
            continue
        try:
            rel = p.relative_to(root)
        except ValueError:
            continue
        if any(part in skip_parts or part.startswith(".") for part in rel.parts):
            continue
        if str(p) in seen or p.stat().st_size > 2 * 1024 * 1024:
            continue
        seen.add(str(p))
        app_files.append(p)
    stats["source_files"] = len(app_files)
    try:
        stats["code_lines"] = sum(len(p.read_text(encoding="utf-8", errors="replace").splitlines()) for p in app_files)
    except OSError:
        pass

    # --- Keil project ----------------------------------------------------
    keil = _find_keil_project(root)
    if keil:
        rel = keil.relative_to(root).as_posix()
        stats["keil_project"] = rel
        try:
            kj = _parse_keil_project(keil)
        except Exception:
            issues.append(_issue("warning", "keil-parse-error", "Keil 工程文件无法解析",
                                 f"{rel} 不是可解析的 XML；无法读取 Device/源文件列表。",
                                 suggestion="确认它是 Keil uVision5 的 .uvprojx（或先用 CubeMX 重新生成工程）。"))
            kj = None
        if kj:
            dev = kj["devices"][0] if kj["devices"] else ""
            stats["keil_device"] = dev
            stats["keil_target"] = kj["targets"][0] if kj["targets"] else ""
            if dev and mcu:
                norm_ioc = re.sub(r"[^A-Z0-9]", "", mcu.upper())
                norm_dev = re.sub(r"[^A-Z0-9]", "", dev.upper())
                mi = re.search(r"STM32[A-Z]\d{3}[A-Z][A-Z0-9]", norm_ioc)
                md = re.search(r"STM32[A-Z]\d{3}[A-Z][A-Z0-9]", norm_dev)
                if mi and md and mi.group(0) != md.group(0):
                    issues.append(_issue("error", "keil-device-mismatch", "Keil 目标芯片与 .ioc MCU 不一致",
                                         f"Keil Device={dev}；.ioc Mcu.Name={mcu}。",
                                         suggestion="在 CubeMX 中确认芯片型号并重新生成 Keil 工程，或在 Keil 中把目标 Device 改为与 .ioc 一致的型号。"))
            missing = []
            for fp in kj["files"][:400]:
                raw = fp.replace("\\", "/")
                if raw.startswith("/") or re.match(r"^[A-Za-z]:/", raw):
                    continue
                cand = (keil.parent / raw)
                if not cand.exists():
                    cand = (root / raw)
                if not cand.exists():
                    missing.append(fp)
            stats["keil_missing_sources"] = len(missing)
            if missing:
                issues.append(_issue("warning", "keil-source-missing", "Keil 工程引用的源文件未找到",
                                     f"{len(missing)} 个 <FilePath> 在工程目录中找不到（可能未一起导入或路径为绝对路径/旧路径）。",
                                     evidence="、".join(missing[:10]) + ("…" if len(missing) > 10 else ""),
                                     suggestion="把完整工程目录一起导入，或在 Keil 的 Project 窗口检查缺失文件并重新添加/重定向。"))

    # --- generated main.c / gpio.c --------------------------------------
    expected_gpios = []
    for pin in pins:
        sig = signals.get(pin, "")
        base = pin.split("-")[0]
        m = re.match(r"^P([A-K])(\d+)", base)
        if not m:
            continue
        exp_mode = _expected_gpio_mode(sig)
        if not exp_mode:
            continue
        pull_raw = ""
        for suffix in ("GPIO_PuPd", "GPIO_Pull", "GPIO_PullUpDown", "GPIO_PuPdDefault"):
            pull_raw = _pin_field(fields, pin, suffix)
            if pull_raw:
                break
        expected_gpios.append({"pin": base, "port": m.group(1), "num": int(m.group(2)),
                               "mode": exp_mode, "pull": _norm_pull(pull_raw), "label": labels.get(pin, "")})

    if gpio_c:
        stats["gpio_init_blocks"] = len(blocks)
        if expected_gpios and not blocks:
            issues.append(_issue("warning", "gpio-init-unparsed", "gpio.c 中没有解析到 HAL_GPIO_Init",
                                 "存在 gpio.c，但未匹配到 CubeMX 常见的 GPIO_InitStruct/HAL_GPIO_Init 结构；可能不是生成代码或初始化写在了别处。",
                                 suggestion="确认 gpio.c 是否为 CubeMX 生成，并人工核对 GPIO 初始化；不要只依赖本工具。"))
        elif expected_gpios and blocks:
            by_pin = defaultdict(list)
            for b in blocks:
                for n in b["pins"]:
                    by_pin[f"{b['port']}{n}"].append(b)
            missing, mode_bad, pull_bad = [], [], []
            for exp in expected_gpios:
                key = f"{exp['port']}{exp['num']}"
                pin_name = "P" + key
                found = by_pin.get(key, [])[-1:]
                if not found:
                    missing.append(f"{pin_name}（{exp['label'] or exp['mode']}）")
                    continue
                if not any(exp["mode"] in (b["mode"] or "").upper() for b in found):
                    got = "、".join(sorted({(b["mode"] or "?") for b in found}))
                    mode_bad.append(f"{pin_name}：.ioc {exp['mode']} / gpio.c {got}")
                if exp["pull"]:
                    if not any(_norm_pull(b["pull"]) == exp["pull"] for b in found):
                        got = "、".join(sorted({(_norm_pull(b["pull"]) or b["pull"] or "?") for b in found}))
                        pull_bad.append(f"{pin_name}：.ioc {exp['pull']} / gpio.c {got}")
            if missing:
                issues.append(_issue("warning", "gpio-init-missing", "gpio.c 未初始化 .ioc 中的部分 GPIO",
                                     "以下 .ioc GPIO 未在 gpio.c 的 HAL_GPIO_Init 块中找到：",
                                     evidence="、".join(missing[:15]) + ("…" if len(missing) > 15 else ""),
                                     suggestion="如果它们应在 gpio.c 初始化，请在 CubeMX 中重新生成代码；若是在其它文件手动初始化，请人工确认。"))
            if mode_bad:
                issues.append(_issue("error", "gpio-mode-mismatch", "gpio.c 的 GPIO 方向与 .ioc 不一致",
                                     "生成代码中的 Mode 与 .ioc 的 Signal 不一致。",
                                     evidence="；".join(mode_bad[:12]),
                                     suggestion="不要在生成区手改；在 CubeMX 中改 Pinout/GPIO 配置后重新生成，或确认是否使用了旧 gpio.c。"))
            if pull_bad:
                issues.append(_issue("warning", "gpio-pull-mismatch", "gpio.c 的上下拉与 .ioc 不一致",
                                     "生成代码中的 Pull 与 .ioc 的上下拉字段不一致。",
                                     evidence="；".join(pull_bad[:12]),
                                     suggestion="核对 CubeMX 中的 GPIO Pull-up/Pull-down 并重新生成代码。"))

    if main_c:
        try:
            mtext = _strip_c_comments(main_c.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            mtext = ""
        if mtext and ("USER CODE BEGIN" in mtext or "HAL_Init" in mtext or '#include "main.h"' in mtext):
            missing_calls = []
            if not re.search(r"\bHAL_Init\s*\(", mtext):
                missing_calls.append("HAL_Init")
            if not re.search(r"\bSystemClock_Config\s*\(", mtext):
                missing_calls.append("SystemClock_Config")
            if expected_gpios and not re.search(r"\bMX_GPIO_Init\s*\(", mtext):
                missing_calls.append("MX_GPIO_Init")
            if missing_calls:
                issues.append(_issue("warning", "main-init-missing", "main.c 缺少常见的初始化调用",
                                     "未在 main.c 中找到：" + "、".join(missing_calls) + "。",
                                     suggestion="若这是 CubeMX 生成工程，确认 main() 中的初始化顺序；手写工程请人工核对时钟/GPIO 初始化是否确实发生在主循环前。"))
            if not re.search(r"while\s*\(\s*1\s*\)|for\s*\(\s*;\s*;\s*\)", mtext):
                issues.append(_issue("warning", "main-loop-missing", "main.c 未找到主循环",
                                     "没有匹配到 `while (1)` 或 `for (;;)` 主循环。",
                                     suggestion="确认程序是否在其它函数/文件中进入主循环；若是裸机固件，请检查 main() 是否意外返回。"))
    stats["gpio_expected"] = len(expected_gpios)
    return issues, stats


def _build_software_pin_table(fields, pins, signals, labels, macros, gpio_c, gpio_blocks):
    """Per-pin view used by the software<->hardware reconciliation UI."""
    by_pin = defaultdict(list)
    for b in gpio_blocks:
        for n in b["pins"]:
            by_pin[f"{b['port']}{n}"].append(b)
    rows = []
    seen = set()
    for pin in pins:
        if pin in seen:
            continue
        seen.add(pin)
        base = pin.split("-")[0]
        sig = signals.get(pin, "")
        label = labels.get(pin, "")
        m = re.match(r"^P([A-K])(\d+)", base)
        port, num = (m.group(1), int(m.group(2))) if m else ("", 0)
        # main.h macro status
        if macros is None:
            mainh = "no-file"
        elif not label:
            mainh = "no-label"
        elif not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", label):
            mainh = "label-invalid"
        elif label not in macros or None in macros[label].values():
            mainh = "missing"
        else:
            got = macros[label]
            mainh = "ok" if (got.get("pin") == num and (not got.get("port") or got.get("port") == port)) else "mismatch"
        # gpio.c HAL_GPIO_Init status
        exp_mode = _expected_gpio_mode(sig)
        gpio = "not-gpio"
        got_mode = ""
        got_pull = ""
        exp_pull = ""
        if exp_mode:
            pull_raw = ""
            for suffix in ("GPIO_PuPd", "GPIO_Pull", "GPIO_PullUpDown", "GPIO_PuPdDefault"):
                pull_raw = _pin_field(fields, pin, suffix)
                if pull_raw:
                    break
            exp_pull = _norm_pull(pull_raw)
            if gpio_c is None:
                gpio = "no-file"
            elif not gpio_blocks:
                gpio = "unparsed"
            else:
                found = by_pin.get(f"{port}{num}", [])[-1:]
                if not found:
                    gpio = "missing"
                else:
                    got_mode = "、".join(sorted({(b["mode"] or "?") for b in found}))
                    got_pull = "、".join(sorted({(_norm_pull(b["pull"]) or b["pull"] or "?") for b in found}))
                    if not any(exp_mode in (b["mode"] or "").upper() for b in found):
                        gpio = "mode-mismatch"
                    elif exp_pull and not any(_norm_pull(b["pull"]) == exp_pull for b in found):
                        gpio = "pull-mismatch"
                    else:
                        gpio = "ok"
        rows.append({
            "pin": pin, "pinBase": base, "port": port, "num": num,
            "signal": sig, "label": label,
            "mainh": mainh,
            "gpio": gpio, "gpioMode": exp_mode or "", "gpioGotMode": got_mode,
            "gpioPull": exp_pull, "gpioGotPull": got_pull,
        })
    return rows


def review_cubemx(path):
    path = Path(path).expanduser().resolve()
    fields = _read_ioc(path)
    pins = []
    for key, value in fields.items():
        m = re.match(r"^Mcu\.Pin(\d+)$", key)
        if m and value:
            pins.append((int(m.group(1)), value))
    pin_list = [p for _, p in sorted(pins)]
    pin_bases = {p.split("-")[0]: p for p in pin_list}

    def signal_of(pin):
        return _pin_field(fields, pin, "Signal")

    def label_of(pin):
        return _pin_field(fields, pin, "GPIO_Label")

    signals = {}
    labels = {}
    for pin in pin_list:
        sig = signal_of(pin)
        if sig:
            signals[pin] = sig
        lab = label_of(pin)
        if lab:
            labels[pin] = lab

    orphan_signals = []
    for key, value in fields.items():
        if not key.endswith(".Signal") or not value:
            continue
        name = key[:-7]
        if name in pin_list or name in pin_bases:
            continue
        if re.match(r"^(P[A-K]\d+|BOOT\d|OSC|RCC)", name):
            orphan_signals.append((name, value))

    mcu = fields.get("Mcu.Name") or fields.get("Mcu.UserName") or fields.get("Device") or ""
    package = fields.get("Mcu.Package") or ""
    project_name = fields.get("ProjectManager.ProjectName") or path.stem
    toolchain = fields.get("ProjectManager.ToolChain") or ""
    firmware = fields.get("ProjectManager.FirmwarePackage") or ""
    project_dir = path.parent

    issues = []
    if not mcu:
        issues.append(_issue("warning", "mcu-missing", "未找到 MCU 型号",
                             ".ioc 里没有 Mcu.Name / Device 字段，无法确认目标芯片。",
                             suggestion="在 CubeMX 中确认芯片型号并重新保存 .ioc。"))
    if not fields.get("ProjectManager.ProjectName"):
        issues.append(_issue("info", "project-name-missing", "未设置工程名",
                             "ProjectManager.ProjectName 为空，生成代码的工程名可能使用默认值。",
                             suggestion="在 Project Manager 中确认工程名/路径后再生成代码。"))
    if not pin_list:
        issues.append(_issue("error", "pins-missing", "未找到引脚配置",
                             "没有读取到 Mcu.PinN 引脚列表；.ioc 可能不完整或不是有效的 CubeMX 配置。",
                             suggestion="确认文件来自 CubeMX 的 Project Manager 保存，并在 CubeMX 中重新打开核对。"))
    dup_pins = [p for p, n in Counter(pin_list).items() if n > 1]
    if dup_pins:
        issues.append(_issue("warning", "pin-duplicate", "Mcu.Pin 列表中出现重复引脚",
                             "重复项：" + "、".join(dup_pins[:12]),
                             suggestion="在 CubeMX 中重新保存；若仍出现，检查是否手工编辑了 .ioc。"))

    missing_signal = [p for p in pin_list if not signal_of(p)]
    if missing_signal:
        issues.append(_issue("warning", "pin-missing-signal", "部分列出的引脚没有 Signal",
                             "未分配信号：" + "、".join(missing_signal[:12]),
                             suggestion="在 CubeMX 中为这些引脚分配功能/GPIO，或从 Pinout 中移除。"))

    all_signals = list(signals.values())
    gpio_signals = [s for s in all_signals if s.startswith("GPIO_")]
    io_count = sum(1 for s in gpio_signals if s.startswith(("GPIO_Input", "GPIO_Output")))
    swdio = signals.get("PA13", "")
    swclk = signals.get("PA14", "")
    if swdio and not swdio.startswith("SYS_") or swclk and not swclk.startswith("SYS_"):
        issues.append(_issue("error", "swd-conflict", "PA13/PA14 被非 SWD 功能占用",
                             "SWD 通常使用 PA13=SYS_JTMS-SWDIO、PA14=SYS_JTCK-SWCLK；当前为 PA13=%r、PA14=%r。"
                             % (swdio or "未配置", swclk or "未配置"),
                             suggestion="若还要用 SWD 下载/调试，请把 PA13/PA14 恢复为 SYS 调试信号；若刻意改成普通 GPIO，确认保持 SWD 被禁用的风险与上电启动行为。"))
    elif not (swdio.startswith("SYS_") and swclk.startswith("SYS_")):
        issues.append(_issue("warning", "swd-missing", "未看到完整的 SWD 调试引脚",
                             "PA13/PA14 未同时分配 SYS 调试信号（当前 PA13=%r、PA14=%r）。"
                             % (swdio or "未配置", swclk or "未配置"),
                             suggestion="如果仍用 SWD 下载/调试，请在 SYS 中选择 Serial Wire；若使用串口 Bootloader/其它调试方式，请确认这是有意配置。"))

    duplicated_signals = []
    for sig, count in Counter(s for s in all_signals if s and not s.startswith(("GPIO_", "SYS_"))).items():
        if count > 1:
            duplicated_signals.append(sig)
    if duplicated_signals:
        issues.append(_issue("error", "signal-duplicate", "同一外设信号被分配到多个引脚",
                             "重复信号：" + "、".join(sorted(duplicated_signals)[:12]),
                             suggestion="在 CubeMX Pinout 里取消多余引脚分配，只保留一个物理引脚。"))

    issues.extend(_peripheral_pair_issues(all_signals))

    for pin, label in labels.items():
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", label):
            issues.append(_issue("warning", "label-invalid", "GPIO 标签不是合法 C 标识符",
                                 f"{pin} 的 GPIO_Label={label!r}，生成代码时可能被改写或无法作为宏使用。",
                                 suggestion="在 CubeMX 中把 User Label 改为字母/数字/下划线且不以数字开头。"))
    dup_labels = [l for l, n in Counter(labels.values()).items() if n > 1]
    if dup_labels:
        detail = "重复标签：" + "、".join(sorted(dup_labels)[:12])
        for lab in sorted(dup_labels)[:6]:
            pins_with = [p for p, l in labels.items() if l == lab]
            detail += f"（{lab}: {'、'.join(pins_with)}）"
        issues.append(_issue("warning", "label-duplicate", "GPIO 标签重复",
                             detail,
                             suggestion="main.h 会为每个标签生成宏；重复标签会造成宏覆盖，请在 CubeMX 中改成唯一名称。"))

    # --- clock hints -----------------------------------------------------
    clock = {}
    for key, value in fields.items():
        if key.startswith("RCC.") and value:
            short = key[4:]
            if short in ("HSE_VALUE", "HSI_VALUE", "LSE_VALUE", "LSI_VALUE", "PLLM", "PLLN",
                         "PLLP", "PLLQ", "PLLR", "PLLMUL", "PLLSourceVirtual", "SYSCLKSource",
                         "SYSCLKFreq_VALUE", "HCLKFreq_Value", "PCLK1Freq_Value", "PCLK2Freq_Value",
                         "AHBCLKDivider", "APB1CLKDivider", "APB2CLKDivider", "ADCCLKDivider"):
                clock[short] = value
    hse_pins = [s for s in all_signals if "OSC_IN" in s or "OSC_OUT" in s or s.startswith("RCC_OSC")]
    if hse_pins and not fields.get("RCC.HSE_VALUE"):
        issues.append(_issue("warning", "hse-value-missing", "使用了外部晶振引脚但没有 HSE_VALUE",
                             "已分配 " + "、".join(hse_pins) + "，但 RCC.HSE_VALUE 为空。",
                             suggestion="在 Clock Configuration 中核对晶振频率；否则系统时钟计算可能与硬件不一致。"))
    try:
        hse_val = float(clock.get("HSE_VALUE", "") or 0)
        if hse_val > 50_000_000:
            issues.append(_issue("warning", "hse-value-large", "HSE_VALUE 看起来过大",
                                 f"RCC.HSE_VALUE={clock.get('HSE_VALUE')} Hz（大于 50 MHz）；常见无源晶振多为 4–50 MHz。",
                                 suggestion="核对实际晶振与 CubeMX 的 HSE 输入频率。"))
    except ValueError:
        pass

    # --- generated code cross-check --------------------------------------
    root = project_dir
    main_h = _find_project_file(root, ["Core/Inc/main.h", "Inc/main.h", "main.h"])
    main_c = _find_project_file(root, ["Core/Src/main.c", "Src/main.c", "main.c"])
    gpio_c = _find_project_file(root, ["Core/Src/gpio.c", "Src/gpio.c", "gpio.c"])
    macros = None
    found_files = []
    for p in (main_h, main_c, gpio_c):
        if p:
            found_files.append(p.relative_to(root).as_posix())
    for pattern in ("*.uvprojx", "*.uvproj", "*.ioc"):
        for p in sorted(root.glob(pattern)):
            rel = p.relative_to(root).as_posix()
            if rel not in found_files:
                found_files.append(rel)
    if not main_h and not main_c and not gpio_c:
        issues.append(_issue("info", "no-generated-code", "未发现生成的 Core 源码",
                             "只读取了 .ioc；同目录下未找到 Core/Inc/main.h、Core/Src/main.c 等。",
                             suggestion="若已生成代码，请把 .ioc 所在工程目录一起提供；否则只能做 .ioc 层面的静态检查。"))
    else:
        if main_h:
            macros = _parse_main_h(main_h.read_text(encoding="utf-8", errors="replace"))
        if main_h and labels:
            missing_macros = []
            mismatches = []
            for pin, label in sorted(labels.items()):
                if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", label):
                    continue
                m = re.match(r"^P([A-K])(\d+)", pin.split("-")[0])
                if not m:
                    continue
                exp_port, exp_pin = m.group(1), int(m.group(2))
                if label not in macros or None in macros[label].values():
                    missing_macros.append(f"{label}（{pin}）")
                    continue
                got = macros[label]
                if got.get("pin") != exp_pin or (got.get("port") and got.get("port") != exp_port):
                    mismatches.append(f"{label}: .ioc {pin} / main.h GPIO{got.get('port') or '?'} P{got.get('pin') if got.get('pin') is not None else '?'}")
            if mismatches:
                issues.append(_issue("error", "mainh-mismatch", "main.h 的标签引脚与 .ioc 不一致",
                                     "；".join(mismatches[:10]),
                                     suggestion="在 CubeMX 中重新生成代码（不要手改生成区），或确认 main.h 是否来自旧版本。"))
            if missing_macros:
                issues.append(_issue("warning", "mainh-missing-label", "部分 GPIO 标签在 main.h 中找不到宏",
                                     "未找到：" + "、".join(missing_macros[:10]),
                                     suggestion="确认代码是否已重新生成；若标签为空说明用户没设 Label，可忽略。"))
            if not macros and labels:
                issues.append(_issue("warning", "mainh-no-macros", "main.h 中没有 GPIOLabel 宏",
                                     "main.h 存在，但未解析到 <Label>_Pin / <Label>_GPIO_Port。",
                                     suggestion="确认它是否为 CubeMX 生成的 main.h，或是否应该用 Core/Inc/main.h。"))
        # USER CODE boundary is useful context, not a problem by itself.
        if main_c:
            try:
                main_text = main_c.read_text(encoding="utf-8", errors="replace")
                # Count user sections as a sanity signal only.
                if "USER CODE BEGIN" not in main_text and "int main" in main_text:
                    issues.append(_issue("info", "main-no-user-marker", "main.c 未发现 USER CODE 标记",
                                         "main.c 存在 int main，但没有 CubeMX 的 USER CODE BEGIN 标记；可能是手写/改名文件。",
                                         suggestion="确认它仍是 CubeMX 生成的入口，避免下次重新生成覆盖业务代码。"))
            except OSError:
                pass

    # CubeMX can generate MX_GPIO_Init directly in main.c.
    init_source = gpio_c or main_c
    blocks = _parse_gpio_c_blocks(
        init_source.read_text(encoding="utf-8", errors="replace"), macros
    ) if init_source else []
    sw_issues, sw_stats = _software_checks(root, fields, pin_list, signals, labels, mcu, main_c, init_source, blocks)
    if not gpio_c and init_source:
        for issue in sw_issues:
            if issue["code"].startswith("gpio-"):
                for key in ("title", "detail", "suggestion", "evidence"):
                    if issue.get(key):
                        issue[key] = issue[key].replace("gpio.c", "main.c")
    issues.extend(sw_issues)
    pin_table = _build_software_pin_table(fields, pin_list, signals, labels, macros, init_source, blocks)
    peripherals = sorted({s.split("_")[0] for s in all_signals if not s.startswith(("GPIO_", "SYS_"))})
    for row in pin_table:
        row["initFile"] = init_source.name if init_source else ""
    stats = {
        "mcu": mcu,
        "package": package,
        "pins": len(pin_list),
        "signals": len(signals),
        "gpio": io_count,
        "labels": len(labels),
        "peripherals": peripherals,
        "clock": clock,
        "toolchain": toolchain,
        "firmware": firmware,
        "generated_files": found_files,
        **sw_stats,
        "pin_rows": len(pin_table),
    }
    title = f"{project_name} · {mcu or path.name}"
    notes = [
        "读取范围：.ioc 引脚/信号/标签/时钟字段" + (" + 已生成 Core 文件" if found_files else "（仅 .ioc）"),
        "未运行 CubeMX 代码生成、Keil 编译或 ST-Link 烧录；CubeMX 自身的引脚复用约束仍以 CubeMX 为准。",
    ]
    limitations = [
        "静态检查只覆盖读到的字段；未读取全部外设参数、NVIC、DMA、时钟树数学计算和生成代码行为。",
        "若 .ioc 与已生成代码不是同一版本，main.h 对照会提示不一致；请先确认文件来源与生成时间。",
        "未做硬件在环/实测；引脚复用是否满足电气时序和外部电路，需要结合原理图与数据手册复核。",
    ]
    return _report(
        "cubemx", title, path, issues, stats, notes=notes, limitations=limitations,
        extra={"projectName": project_name, "toolchain": toolchain, "firmware": firmware,
               "generated_files": found_files, "pinTable": pin_table},
    )


# --------------------------------------------------------------------------
# JLCEDA Pro .epro2 (V3 log archive, direct read-only parser)
# --------------------------------------------------------------------------

def _parse_epru(text):
    """Return V3 documents and stats from one .epru log text."""
    docs = []
    current = None
    bad = 0
    for raw in text.splitlines():
        if "||" not in raw:
            bad += 1
            continue
        outer_s, inner_s = raw.split("||", 1)
        try:
            outer = json.loads(outer_s)
            inner_s = inner_s.rstrip("|")
            inner = json.loads(inner_s) if inner_s else ""
        except Exception:
            bad += 1
            continue
        if not isinstance(outer, dict):
            bad += 1
            continue
        if outer.get("type") == "DOCHEAD" and isinstance(inner, dict):
            current = {"head": inner, "records": []}
            docs.append(current)
        if current is not None:
            current["records"].append((outer, inner))
    return docs, bad


def _latest_records(records):
    latest = {}
    for outer, inner in records:
        typ = outer.get("type")
        if typ == "DOCHEAD":
            continue
        oid = outer.get("id")
        key = (typ, json.dumps(oid, ensure_ascii=False, sort_keys=True) if not isinstance(oid, str) else oid)
        ticket = outer.get("ticket") or 0
        prev = latest.get(key)
        if prev is None or ticket >= prev[0]:
            latest[key] = (ticket, outer, inner)
    return [(o, i) for _, o, i in latest.values() if i not in ("", None)]


def _doc_meta(doc):
    for outer, inner in doc["records"]:
        if outer.get("type") == "META" and isinstance(inner, dict):
            return inner
    return {}


def _epro2_title(zf, names, docs):
    title = ""
    if "project2.json" in names:
        try:
            p2 = json.loads(zf.read("project2.json").decode("utf-8", errors="replace"))
            title = str(p2.get("title") or "")
        except Exception:
            pass
    pcb_titles = []
    for d in docs:
        if d["head"].get("docType") == "PCB":
            meta = _doc_meta(d)
            if meta.get("title"):
                pcb_titles.append(str(meta["title"]))
    return title or (pcb_titles[0] if pcb_titles else "")


def review_epro2(path):
    path = Path(path)
    if not zipfile.is_zipfile(path):
        raise ReviewError("不是有效的 JLCEDA Pro .epro2（应为 ZIP 归档）。")
    try:
        zf = zipfile.ZipFile(path)
    except Exception as exc:
        raise ReviewError("无法打开 .epro2 归档：" + str(exc)) from None
    with zf:
        names = zf.namelist()
        epru_names = [n for n in names if n.lower().endswith(".epru")]
        if not epru_names:
            raise ReviewError(".epro2 归档中没有 .epru 设计日志；可能是其它格式或导出不完整。")
        docs = []
        bad_lines = 0
        for epru in epru_names:
            try:
                text = zf.read(epru).decode("utf-8", errors="replace")
            except Exception as exc:
                raise ReviewError("读取 .epru 失败：" + str(exc)) from None
            ds, bad = _parse_epru(text)
            docs.extend(ds)
            bad_lines += bad
        project_title = _epro2_title(zf, names, docs)
    if not docs:
        raise ReviewError("没有在 .epru 中找到 V3 DOCHEAD 文档；无法读取工程。")

    title = project_title or path.stem
    doc_types = Counter(d["head"].get("docType") for d in docs)
    footprint_titles = {}
    device_titles = {}
    for d in docs:
        meta = _doc_meta(d)
        if d["head"].get("docType") == "FOOTPRINT":
            footprint_titles[d["head"].get("uuid")] = meta.get("title") or ""
        elif d["head"].get("docType") == "DEVICE":
            device_titles[d["head"].get("uuid")] = meta.get("title") or ""

    issues = []
    stats = {
        "documents": len(docs),
        "doc_types": dict(doc_types),
        "components": 0,
        "missing_designators": 0,
        "duplicate_designator_groups": 0,
        "named_nets": 0,
        "dfm_drc": "not_run",
    }
    boards = []
    any_pcb = False
    for d in docs:
        if d["head"].get("docType") != "PCB":
            continue
        any_pcb = True
        meta = _doc_meta(d)
        board_name = str(meta.get("title") or d["head"].get("uuid") or "PCB")
        records = _latest_records(d["records"])
        attrs_by_parent = defaultdict(dict)
        for outer, inner in records:
            if outer.get("type") == "ATTR" and isinstance(inner, dict):
                attrs_by_parent[str(inner.get("parentId", ""))][str(inner.get("key", ""))] = str(inner.get("value", "") or "")
        components = []
        for outer, inner in records:
            if outer.get("type") != "COMPONENT" or not isinstance(inner, dict):
                continue
            cid = str(outer.get("id", ""))
            attrs = attrs_by_parent.get(cid, {})
            components.append({
                "id": cid,
                "designator": attrs.get("Designator", "").strip(),
                "footprint": footprint_titles.get(attrs.get("Footprint", ""), attrs.get("Footprint", "")),
                "device": device_titles.get(attrs.get("Device", ""), attrs.get("Device", "")),
            })
        stats["components"] += len(components)
        boards.append({"name": board_name, "components": len(components)})

        designators = [c["designator"] for c in components]
        empty = [c for c in components if not c["designator"]]
        stats["missing_designators"] += len(empty)
        if empty:
            ev = "、".join(
                f"{c['id']}（{c['device'] or c['footprint'] or '未识别器件'}）" for c in empty[:10]
            )
            issues.append(_issue(
                "error", "epro2-missing-designators",
                f"{board_name}：{len(empty)} 个元件没有位号",
                f"共 {len(components)} 个元件，其中 {len(empty)} 个 Designator 为空；BOM/坐标文件无法唯一定位它们。",
                evidence=ev + ("…" if len(empty) > 10 else ""),
                suggestion="在嘉立创EDA 中执行『工具 → 重新标注位号』或手动补全位号（尤其 IC、晶振、连接器等），再检查 BOM/贴片坐标。",
            ))
        counts = Counter(x for x in designators if x)
        dup = {name: n for name, n in counts.items() if n > 1}
        stats["duplicate_designator_groups"] += len(dup)
        if dup:
            ordered = sorted(dup.items(), key=lambda kv: (-kv[1], kv[0]))
            ev = "、".join(f"{name}×{n}" for name, n in ordered[:12])
            involved = sum(dup.values())
            issues.append(_issue(
                "error", "epro2-duplicate-designators",
                f"{board_name}：{len(dup)} 个位号重复，涉及 {involved} 个元件",
                f"位号必须唯一；重复位号会让 BOM 合并错误、贴片坐标歧义，并让调试/装配找不到唯一器件。",
                evidence=ev + ("…" if len(dup) > 12 else ""),
                suggestion="在 EDA 中重新排序/标注位号（Annotate），确认是否有复制模块后未重新编号；重跑 BOM 与 DRC。",
            ))
        odd = sorted({x for x in designators if x and not re.match(r"^[A-Z]+[0-9]+$", x)})
        if odd:
            issues.append(_issue(
                "warning", "epro2-designator-format",
                f"{board_name}：位号格式不常见",
                "以下位号不符合常见的『大写字母+数字』格式：" + "、".join(odd[:15]),
                evidence="、".join(odd[:15]),
                suggestion="确认它们不是手写的临时位号；量产 BOM/贴片前统一成标准位号。",
            ))

        # Net information: PAD_NET is the authoritative per-pad mapping in this log.
        pad_nets = [inner for outer, inner in records if outer.get("type") == "PAD_NET" and isinstance(inner, dict)]
        named = [str(x.get("padNet") or "").strip() for x in pad_nets if str(x.get("padNet") or "").strip()]
        if not named:
            for typ in ("PAD", "POLY", "FILL", "LINE", "ARC", "VIA"):
                for outer, inner in records:
                    if outer.get("type") == typ and isinstance(inner, dict):
                        n = str(inner.get("netName") or "").strip()
                        if n:
                            named.append(n)
        net_counts = Counter(named)
        named_unique = sorted(net_counts)
        stats["named_nets"] = max(stats["named_nets"], len(named_unique))
        pad_assigned = sum(1 for x in pad_nets if str(x.get("padNet") or "").strip())
        copper_counts = Counter()
        for outer, inner in records:
            if outer.get("type") in ("POLY", "FILL", "LINE", "ARC", "VIA") and isinstance(inner, dict):
                try:
                    lid = int(inner.get("layerId") or 0)
                except (TypeError, ValueError):
                    lid = 0
                if lid in (1, 2):
                    copper_counts[outer.get("type")] += 1
        if not named_unique:
            issues.append(_issue(
                "error", "epro2-no-nets",
                f"{board_name}：没有可用的网络分配（网表为空）",
                f"读取到 {len(pad_nets)} 条 PAD_NET 记录，其中已分配网络 0 条；PAD/POLY/FILL/LINE/ARC/VIA 的 netName 也为空。"
                "无法核对原理图↔PCB、生成有效网表或做连通性/DRC 判断。",
                evidence="PAD_NET 已分配 0；铜层图元（layer 1/2）：" + "、".join(f"{k}×{v}" for k, v in copper_counts.items() or [("（无）", 0)]),
                suggestion="先确认工程是否只导出了 PCB 图形/位号：在 LCEDA 中重新从原理图更新 PCB（设计 → 导入变更/更新 PCB），或导出完整工程副本；检查网络标签与铜皮/走线是否真的已连接。",
            ))
            stats["pad_nets_assigned"] = 0
        else:
            stats["pad_nets_assigned"] = pad_assigned
            single = [n for n, c in net_counts.items() if c == 1]
            if single:
                issues.append(_issue(
                    "warning", "epro2-single-pad-nets",
                    f"{board_name}：{len(single)} 个网络只连接了 1 个焊盘",
                    "这些网络可能悬空、仅测试点，或漏接另一端。",
                    evidence="、".join(single[:20]) + ("…" if len(single) > 20 else ""),
                    suggestion="在原理图/PCB 中核对这些网络是否应为单点测试点；若不是，补齐连接。",
                ))

    sch_docs = [d for d in docs if "SCH" in str(d["head"].get("docType") or "").upper()]
    if not sch_docs:
        issues.append(_issue(
            "warning", "epro2-no-schematic",
            "工程包内没有原理图页文档（SCH_PAGE）",
            "归档只发现 PCB/器件库/符号文档，没有可核对连接关系的原理图页；无法做原理图↔PCB 核对，也不能从本归档导出原理图 BOM。",
            evidence="文档类型计数：" + "、".join(f"{k}×{v}" for k, v in doc_types.most_common()) + f"；.epru 解析坏行 {bad_lines}",
            suggestion="若这是从在线工程导出的副本，请确认包含原理图；也可改用『工程副本 .eprj2/.eprj3』交给本机 LCEDA CLI 审阅（可运行 DRC/导出 BOM）。",
        ))
    if not any_pcb:
        issues.append(_issue("warning", "epro2-no-pcb", "工程包内没有 PCB 文档",
                             "未找到 docType=PCB 的文档，无法检查封装/位号/网络。",
                             suggestion="确认归档来自包含 PCB 的完整工程。"))
    issues.append(_issue(
        "info", "epro2-direct-read-only",
        "本报告来自 .epro2 归档的直接解析",
        "只读检查结构、位号与网络字段；没有调用 LCEDA 编辑器，因此未运行 DRC/ERC，也未检查安全间距/线宽/铜皮。",
        suggestion="如需 DRC、BOM 与网表导出，请在 LCEDA 中把工程另存为 .eprj2 或解包为 .eprj3 副本，再用本工具审阅（调用本机 LCEDA CLI）。",
    ))

    if not project_title:
        title = "（未命名 EDA 工程）"
    title = f"{title}" + (f" · {boards[0]['name']}" if boards and boards[0]["name"] and boards[0]["name"] not in title else "")
    if stats["documents"]:
        pass
    notes = [
        f"归档：{path.name}；文档 {len(docs)} 个（" + "、".join(f"{k}×{v}" for k, v in doc_types.most_common(5)) + "）",
        "解析方式：直接读取 .epru 的 V3 日志（最终一致性取每个 type+id 的最大 ticket），只读、不改原文件。",
    ]
    limitations = [
        "未调用编辑器 DRC/ERC；无法判断铜距、线宽、阻焊、板框、叠层、丝印等制造规则是否通过。",
        "直接解析关注元件位号、网络分配与工程完整性，不等同于电气验证；请以 LCEDA/CubeMX 与数据手册为准。",
        "未检查固件与外设配置是否匹配；可在界面里同时把 CubeMX .ioc 的审阅结果 / 网表交给 AI 对照讨论（AI 也不会自动修改工程）。",
    ]
    extra = {"boards": boards, "pcbCount": len([d for d in docs if d["head"].get("docType") == "PCB"])}
    return _report("lceda_epro2", title, path, issues, stats, notes=notes, limitations=limitations, extra=extra)


# --------------------------------------------------------------------------
# JLCEDA Pro via installed CLI (.eprj2 / .eprj3)
# --------------------------------------------------------------------------

_LCEDA_EXTRACT_JS = lceda.EXTRACT_JS


def _find_lceda_exe(exe=None):
    try:
        return lceda.find_cli(exe)
    except lceda.LcedaError as exc:
        raise ReviewError(str(exc)) from None


def _run_lceda(exe, args, timeout=90):
    try:
        return lceda.run(args, timeout=timeout, exe=exe)
    except lceda.LcedaError as exc:
        raise ReviewError(str(exc)) from None


def _bom_stats(text):
    text = str(text or "").strip("\ufeff\r\n ")
    if not text:
        return {"rows": 0, "components": 0, "duplicate_groups": {}, "empty": 0}
    lines = text.splitlines()
    delimiter = "\t" if "\t" in lines[0] else ","
    try:
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
        rows = list(reader)
    except Exception:
        rows = []
    keys = list(rows[0].keys()) if rows else []
    def get(row, names):
        for name in names:
            if name in row and row[name] is not None:
                return str(row[name]).strip()
        return ""
    designators = []
    for row in rows:
        raw = get(row, ["Designator", "位号", "位号(Designator)"])
        designators.extend(x for x in re.split(r"[,，\s]+", raw) if x)
    counts = Counter(designators)
    return {
        "rows": len(rows),
        "components": len(designators),
        "duplicate_groups": {k: v for k, v in counts.items() if v > 1},
        "empty": sum(1 for r in rows if not get(r, ["Designator", "位号", "位号(Designator)"])),
    }


def _flatten_pcb_drc(items):
    out = []
    def walk(node, path):
        if isinstance(node, dict):
            children = node.get("list")
            if isinstance(children, list):
                label = str(node.get("name") or "")
                for child in children:
                    walk(child, path + ([label] if label else []))
                return
            if node.get("visible") is False:
                return
            explanation = node.get("explanation")
            if isinstance(explanation, dict):
                msg = explanation.get("str") or ""
            else:
                msg = str(explanation or "")
            title = node.get("errorType") or node.get("ruleName") or node.get("name") or "PCB DRC"
            rule = node.get("ruleName") or ""
            out.append({"title": str(title), "rule": str(rule), "message": str(msg), "path": list(path),
                        "obj1": node.get("obj1"), "obj2": node.get("obj2")})
        elif isinstance(node, str):
            out.append({"title": "PCB DRC", "rule": "", "message": node, "path": list(path), "obj1": None, "obj2": None})
    for item in items or []:
        walk(item, [])
    return out


def _lceda_issues_from_value(value, source_path):
    issues = []
    boards = value.get("boards") or []
    title = str(value.get("title") or Path(source_path).stem)
    stats = {"boards": len(boards), "bom_rows": 0, "components": 0, "named_nets": 0,
             "sch_drc": 0, "pcb_drc": 0, "netlist_chars": 0}
    total_sch = 0
    total_pcb = 0
    for board in boards:
        bname = str(board.get("board") or "Board")
        if board.get("schErr"):
            issues.append(_issue("warning", "lceda-sch-open", f"{bname}：原理图读取失败",
                                 str(board.get("schErr"))[:300],
                                 suggestion="在 LCEDA 中打开原理图并确认图页正常；若工程只有 PCB，请忽略。"))
        if board.get("pcbErr"):
            issues.append(_issue("warning", "lceda-pcb-open", f"{bname}：PCB 读取失败",
                                 str(board.get("pcbErr"))[:300],
                                 suggestion="在 LCEDA 中打开 PCB 文档并确认工程完整。"))
        bom = _bom_stats(board.get("bomText"))
        stats["bom_rows"] += bom["rows"]
        stats["components"] += bom["components"]
        if board.get("bomText") is not None and bom["components"] == 0:
            issues.append(_issue("warning", "lceda-bom-empty", f"{bname}：原理图 BOM 为空",
                                 "从原理图导出的 BOM 没有元件位号；无法检查重复位号/BOM 完整性。",
                                 suggestion="确认原理图器件是否勾选了加入 BOM/转换 PCB，然后在 LCEDA 中重新导出。"))
        if bom["duplicate_groups"]:
            ev = "、".join(f"{k}×{v}" for k, v in list(bom["duplicate_groups"].items())[:12])
            issues.append(_issue("error", "lceda-bom-duplicate", f"{bname}：BOM 位号重复（{len(bom['duplicate_groups'])} 组）",
                                 "BOM 中同一位号出现多次，会导致采购/贴片数量错误。",
                                 evidence=ev,
                                 suggestion="在原理图/PCB 中重新标注位号后重新导出 BOM。"))
        if bom["empty"]:
            issues.append(_issue("warning", "lceda-bom-empty-ref", f"{bname}：{bom['empty']} 行 BOM 没有位号",
                                 "BOM 的 Designator 列存在空值。",
                                 suggestion="在 LCEDA 中补全位号并重新导出 BOM。"))
        net_text = str(board.get("netText") or "")
        stats["netlist_chars"] += len(net_text)
        net_lines = net_text.splitlines()
        net_count = sum(1 for ln in net_lines if ln.strip() == "(")
        stats["named_nets"] += net_count
        if board.get("netText") is not None and not net_text.strip():
            issues.append(_issue("warning", "lceda-netlist-empty", f"{bname}：导出的网表为空",
                                 "原理图没有可用网表，无法与 PCB 对照。",
                                 suggestion="确认原理图有器件与网络并已保存，再导出网表；检查是否存在网表校验错误。"))
        sch = board.get("schDrc")
        if isinstance(sch, list):
            total_sch += len(sch)
            for entry in sch[:40]:
                if isinstance(entry, str):
                    issues.append(_issue("warning", "sch-drc", f"{bname}：原理图 DRC 提示", entry[:300],
                                         suggestion="在 LCEDA 中打开原理图，运行 DRC 查看并修复该项。"))
                    continue
                if not isinstance(entry, dict):
                    continue
                typ = str(entry.get("type") or "warn").lower()
                sev = "error" if typ in ("error", "fatalerror", "fatal") else "warning"
                rule = str(entry.get("rule") or "DRC")
                primitives = entry.get("primitives") if isinstance(entry.get("primitives"), list) else []
                names = [str(p.get("name")) for p in primitives if isinstance(p, dict) and p.get("name")]
                ev = "、".join(names[:8]) + ("…" if len(names) > 8 else "")
                issues.append(_issue(sev, "sch-drc", f"{bname}：原理图 DRC · {rule}",
                                     f"{len(primitives)} 个图元涉及该规则。" if primitives else "原理图 DRC 报告了该规则。",
                                     evidence=ev,
                                     suggestion="在 LCEDA 中打开原理图，运行『设计规则检查(DRC)』查看该规则明细并修复；修复后重新运行。"))
        pcb = board.get("pcbDrc")
        if isinstance(pcb, list):
            flat = _flatten_pcb_drc(pcb)
            total_pcb += len(flat)
            for item in flat[:40]:
                ev = " / ".join(x for x in item.get("path", []) if x)
                issues.append(_issue("error", "pcb-drc", f"{bname}：PCB DRC · {item['title']}",
                                     item.get("message") or "PCB DRC 报告了问题。",
                                     evidence=ev,
                                     suggestion="在 LCEDA 中打开 PCB，按 DRC 列表定位；若是网表不一致，先执行『从原理图更新 PCB/导入变更』并逐项确认后再重跑 DRC。"))
            if not flat:
                issues.append(_issue("info", "pcb-drc-clean", f"{bname}：PCB DRC 未报告违规", "本地 LCEDA 编辑器 DRC 返回空列表。",
                                     suggestion="仍建议人工核对丝印、装配、电源与高频/模拟布局等 DRC 不覆盖的内容。"))
        else:
            issues.append(_issue("info", "pcb-drc-not-run", f"{bname}：未取得 PCB DRC 结果",
                                 "LCEDA CLI 未返回 PCB DRC 列表（可能没有 PCB 或接口未开放）。",
                                 suggestion="在 LCEDA 的 PCB 界面手动运行 DRC 并查看结果。"))
        if isinstance(sch, list) and not sch:
            issues.append(_issue("info", "sch-drc-clean", f"{bname}：原理图 DRC 未报告违规", "本地 LCEDA 编辑器原理图 DRC 返回空列表。",
                                 suggestion="DRC 不等于设计正确，仍建议人工复核关键网络与器件参数。"))
    stats["sch_drc"] = total_sch
    stats["pcb_drc"] = total_pcb
    return title, issues, stats


def _extract_lceda_value(path, lceda_exe=None):
    """Use the embedded LCEDA CLI driver; convert errors to ReviewError."""
    try:
        return lceda.extract_project(path, exe=lceda_exe)
    except lceda.LcedaError as exc:
        raise ReviewError(str(exc)) from None


def _lceda_report_from_value(value, path):
    title, issues, stats = _lceda_issues_from_value(value, path)
    boards = [{"name": b.get("board", "")} for b in value.get("boards", [])]
    notes = [
        f"通过本机 LCEDA Pro CLI 只读打开工程（未调用保存）；工程『{title}』，板卡 {len(boards)} 个。",
        "已运行：原理图 DRC、PCB DRC、原理图 BOM 导出与 Protel 网表导出；只读取，不修改设计。",
    ]
    limitations = [
        "DRC 是 LCEDA 编辑器的静态规则结果，不是完整工程正确性证明；请以编辑器明细和人工复核为准。",
        "未进行 CubeMX/固件引脚映射对照、编译或实物验证；可在另一份 CubeMX .ioc 审阅后再让 AI 对照讨论。",
        "BOM/网表由 LCEDA CLI 导出；若原理图网络/元器件本身有误，工具不会代替你修正设计。",
    ]
    return _report("lceda_cli", title, path, issues, stats, notes=notes, limitations=limitations,
                   extra={"boards": boards})


def review_lceda_cli(path, lceda_exe=None):
    path = Path(path)
    value = _extract_lceda_value(path, lceda_exe)
    return _lceda_report_from_value(value, path)


# --------------------------------------------------------------------------
# Dispatch / CLI
# --------------------------------------------------------------------------

def _select_ioc(root, paths):
    depth = min(len(path.relative_to(root).parts) for path in paths)
    matches = [path for path in paths if len(path.relative_to(root).parts) == depth]
    if len(matches) != 1:
        raise ReviewError("同一层级有多个 .ioc，请选定单个工程目录或 .ioc 文件：" +
                          "、".join(p.relative_to(root).as_posix() for p in matches[:6]))
    return matches[0]


def review_project(target, lceda_exe=None):
    raw = str(target or "").strip().strip('"').strip("'")
    if not raw:
        raise ReviewError("请填写工程路径（.ioc 文件、CubeMX 工程目录，或 .epro2 / .eprj2 / .eprj3）。")
    if len(raw) > 1024:
        raise ReviewError("工程路径过长。")
    path = Path(raw).expanduser()
    if not path.exists():
        raise ReviewError("找不到工程路径：" + raw)
    if path.is_dir():
        if path.suffix.lower() == ".eprj3":
            return review_lceda_cli(path, lceda_exe)
        iocs = sorted(path.glob("*.ioc")) + sorted(path.glob("*/*.ioc")) + sorted(path.glob("*/*/*.ioc"))
        if iocs:
            # Prefer shallow .ioc next to the directory, not a bundled library copy.
            return review_cubemx(_select_ioc(path, iocs))
        epros = sorted(path.glob("*.epro2"))
        if epros:
            return review_epro2(epros[0])
        if (path / "project.json").exists() or (path / "project2.json").exists() or (path / "SHEET").exists() or (path / "PCB").exists():
            return review_lceda_cli(path, lceda_exe)
        raise ReviewError("目录里没有找到 .ioc，也不像 LCEDA 工程目录（缺少 project.json/project2.json/SHEET/PCB）。")
    suffix = path.suffix.lower()
    if suffix == ".ioc":
        return review_cubemx(path)
    if suffix == ".epro2":
        return review_epro2(path)
    if suffix in (".eprj2", ".eprj3", ".eprj"):
        return review_lceda_cli(path, lceda_exe)
    if suffix == ".epro":
        raise ReviewError("旧版 .epro（V2 归档）请先在嘉立创EDA 中另存为 .eprj2 或解包为 .eprj3 副本，再用本工具审阅；.epro2 可直接审阅。")
    raise ReviewError("暂不支持该文件类型：%s。支持 CubeMX .ioc / 工程目录，嘉立创EDA .epro2、.eprj2、.eprj3。" % suffix)


def review_upload(files, name="导入工程"):
    """Review files imported in the browser, without needing a local path.

    files: [{"path": "relative/path", "data": str, "encoding": "utf-8"|"base64"}]
    Writes only to a temporary directory, runs the normal review, deletes it.
    Supports a zipped CubeMX folder, a `.ioc` + source files, or one `.epro2`.
    """
    if not isinstance(files, list) or not files:
        raise ReviewError("没有收到导入文件。请选择 .ioc / 源文件 / .zip / .epro2。")
    if len(files) > 800:
        raise ReviewError("导入文件过多（最多 800 个）；请只选择工程必要文件或打包成 ZIP。")
    tmp = tempfile.mkdtemp(prefix="chippilot-review-import-")
    total = 0
    zip_entries = 0
    try:
        root = Path(tmp) / "project"
        root.mkdir(parents=True, exist_ok=True)
        for item in files:
            if not isinstance(item, dict):
                raise ReviewError("导入文件格式不正确。")
            rel = str(item.get("path") or "").replace("\\", "/").strip()
            if not rel or len(rel) > 500 or rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
                raise ReviewError("导入文件路径不安全或为空：" + rel[:80])
            parts = [x for x in rel.split("/") if x not in ("", ".")]
            if any(x == ".." for x in parts):
                raise ReviewError("导入文件路径包含 ..，已拒绝。")
            rel = "/".join(parts)
            data = item.get("data")
            if not isinstance(data, str):
                raise ReviewError("导入文件内容必须是字符串：" + rel[:80])
            enc = str(item.get("encoding") or "utf-8").lower()
            try:
                raw = base64.b64decode(data, validate=False) if enc == "base64" else data.encode("utf-8")
            except Exception:
                raise ReviewError("导入文件解码失败：" + rel[:80]) from None
            total += len(raw)
            if total > 32 * 1024 * 1024:
                raise ReviewError("导入内容超过 32 MB 上限；请只导入必要文件或精简 ZIP。")
            low = rel.lower()
            if low.endswith(".zip"):
                try:
                    zf = zipfile.ZipFile(io.BytesIO(raw))
                except Exception:
                    raise ReviewError("ZIP 无法打开：" + rel[:80]) from None
                with zf:
                    for info in zf.infolist():
                        if info.is_dir():
                            continue
                        zip_entries += 1
                        if zip_entries > 800:
                            raise ReviewError("ZIP 内文件过多（最多 800 个）。")
                        ep = str(info.filename).replace("\\", "/")
                        eparts = [x for x in ep.split("/") if x not in ("", ".")]
                        if not eparts or any(x == ".." for x in eparts) or ep.startswith("/") or re.match(r"^[A-Za-z]:", ep):
                            raise ReviewError("ZIP 内路径不安全，已拒绝：" + ep[:80])
                        if any(x in ("__MACOSX",) for x in eparts):
                            continue
                        total += info.file_size
                        if total > 32 * 1024 * 1024:
                            raise ReviewError("ZIP 解压后超过 32 MB 上限。")
                        dest = root.joinpath(*eparts)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open(info) as src, open(dest, "wb") as out:
                            shutil.copyfileobj(src, out)
            else:
                dest = root.joinpath(*parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw)
        iocs = sorted(root.glob("*.ioc")) + sorted(root.glob("*/*.ioc")) + sorted(root.glob("*/*/*.ioc"))
        epros = sorted(root.rglob("*.epro2"))
        if iocs:
            report = review_cubemx(_select_ioc(root, iocs))
        elif epros:
            report = review_epro2(epros[0])
        else:
            raise ReviewError("导入的文件里没有找到 CubeMX .ioc 或嘉立创EDA .epro2。请选择含 .ioc 的工程目录/ZIP；只选若干 .c/.h 无法确定工程入口。")
        report["path"] = "导入：" + (name or report.get("title") or "工程")
        report["imported"] = True
        report.setdefault("notes", []).append("文件由页面导入到临时目录后只读解析；原文件未修改，临时目录已清理。")
        return report
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="ChipPilot 工程审阅（只读）：STM32CubeMX .ioc / JLCEDA Pro .epro2/.eprj2/.eprj3")
    parser.add_argument("path", help="工程文件或目录")
    parser.add_argument("--json", action="store_true", help="输出 JSON 报告")
    parser.add_argument("--lceda-exe", default=None, help="lceda-pro.exe 路径（可选）")
    args = parser.parse_args(argv)
    try:
        report = review_project(args.path, lceda_exe=args.lceda_exe)
    except ReviewError as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("== ChipPilot 工程审阅 ==")
        print(report["title"])
        print("路径:", report["path"])
        print("汇总: 错误 %d / 警告 %d / 提示 %d" % (
            report["summary"]["errors"], report["summary"]["warnings"], report["summary"]["infos"]))
        for i, issue in enumerate(report["issues"], 1):
            print("\n[%d] %s  %s" % (i, issue["severity"].upper(), issue["title"]))
            print("  " + issue["detail"])
            if issue["evidence"]:
                print("  证据: " + issue["evidence"])
            if issue["suggestion"]:
                print("  建议: " + issue["suggestion"])
        for note in report.get("limitations", []):
            print("\n注意: " + note)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
