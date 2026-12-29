"""Build the offline, chat-style ChipPilot v1.2 workspace.

The v0.1 rule engine stays the single source of truth for wiring analysis,
simulation and HAL proposals.  This module packages its results as JSON and
inlines a small, dependency-free chat application into one HTML file that can
be opened directly in a browser (file://), with no server or network access.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import __version__
from .board import HEADER, RESERVED, read_board
from .engine import Firmware, analyze, report
from .mcu_data import MCU_FAMILIES, MCU_NOTE
from .reconcile import example_reports

HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[1]
CHAT_DIR = ROOT / "examples" / "chat"

POSITIONS = ("1-2", "2-3", "open")
FIRMWARE_IDS = ("old", "new")

FIRMWARE_INFO = {
    "old": {
        "label": "旧固件",
        "button": "旧 · 读 PB1",
        "active": "PB1",
        "source": "firmware/include/cp_map.h",
        "note": "包内基准头文件；采样脚指向 PB1。",
    },
    "new": {
        "label": "新固件",
        "button": "新 · 读 PA7",
        "active": "PA7",
        "source": "由 JP1 2-3 导出的 cp_map.h",
        "note": "按 JP1 2-3 的新头文件重新编译并人工烧录后的假设版本。",
    },
}

RESERVED_ORDER = ["PA13", "PA14", "PA15", "PB3", "PB4", "PB2", "PA11", "PA12"]


def _header_pins(board):
    """One row per physical header pin, in board order (J1.1 ... J2.3)."""
    order = ["J1.1", "J1.2", "J1.3", "J1.4", "J2.1", "J2.2", "J2.3"]
    first = {}
    for row in board.pins:
        first.setdefault(row["header"], row)
    rows = []
    for header in order:
        row = first[header]
        rows.append({
            "header": header,
            "net": row["net"],
            "name": row["name"],
            "pin": row["pin"],
            "role": row["role"],
            "power": row["role"] == "on_dev_board_power_reference",
        })
    return rows


def _i2c(board):
    cfg = board.cfg
    return {
        "bus": "I2C1",
        "scl": "PB6",
        "sda": "PB7",
        "speed": "100 kHz",
        "electrical": "开漏 · 3.3 V 共地",
        "pullups": "R1 / R2 各 4.7 kΩ → 3V3",
        "decoupling": "C1 10 µF · C2 / C3 各 100 nF",
        "oled": {
            "model": "HS96L03W2C03",
            "controller": "SSD1315",
            "resolution": "128 × 64",
            "candidates": list(cfg["oled_candidates_7bit"]),
            "note": "两个 7 位候选地址；实际模块的电源极性需先核对。",
        },
        "sensor": {
            "model": "AHT20",
            "address": cfg["sensor_7bit"],
            "note": "按贴片裸片设计；若到货是模块，须按模块丝印重新映射。",
        },
        "jp2": cfg["jp2"],
        "jp3": cfg["jp3"],
        "openLines": board.sensor_lines_open,
        "note": "当前页面没有执行 I²C 探测。地址应答只能证明有设备响应，无法确认型号或数据准确性。",
    }


def build_data():
    """Build the complete, deterministic data bundle for the chat demo."""
    board = read_board()
    old = Firmware.read(HEADER)
    if old != Firmware.from_board(board, "1-2"):
        raise ValueError("firmware/include/cp_map.h 不是 JP1 1-2 的基准映射")
    new = Firmware.from_board(board, "2-3")
    variants = {"old": old, "new": new}

    analyses = {}
    exports = {}
    for pos in POSITIONS:
        for fw_id in FIRMWARE_IDS:
            fw = variants[fw_id]
            case = analyze(board, pos, fw)
            key = f"{pos}|{fw_id}"
            analyses[key] = {**case, "key": key, "firmware": fw_id}
            if case["state"] == "CHANGE" and case["patch"]:
                proposal = Firmware.from_board(board, pos)
                review = report(board, fw, pos)
                exports[key] = {
                    "target": board.route(pos),
                    "firmware": fw_id,
                    "files": [
                        {
                            "name": "cp_map.h",
                            "mime": "text/x-c",
                            "hint": f"JP1 {pos} 的新映射 · 读取脚 {proposal.active}",
                            "content": proposal.render(),
                        },
                        {
                            "name": "cp_map.diff",
                            "mime": "text/plain",
                            "hint": "审查用：本次只有两行差异",
                            "content": case["patch"],
                        },
                        {
                            "name": "review.json",
                            "mime": "application/json",
                            "hint": "当时的离线推演记录",
                            "content": json.dumps(review, ensure_ascii=False, indent=2) + "\n",
                        },
                    ],
                }

    demo = report(board, old, "2-3", demo=True)
    demo_steps = []
    for i, step in enumerate(demo["steps"]):
        demo_steps.append({
            "index": i,
            "title": step["title"],
            "state": step["state"],
            "position": step["position"],
            "output": step["output"],
            "connected": step["connected"],
            "reads": step["reads"],
            "advice": step["advice"],
            "prediction": step["prediction"],
            "patch": step["patch"],
        })

    cfg = board.cfg
    return {
        "schema": "chippilot.chat/1",
        "pinExamples": example_reports(),
        "meta": {
            "product": "ChipPilot 芯航",
            "version": f"v{__version__}",
            "edition": "副本设计 + 工程对账版",
            "subtitle": "STM32 软硬件工程对账",
            "board": "F103 BASE / R1",
            "status": "只读工程对账 · 离线推演 · 可选串口检测",
            "evidence": "offline_rules_serial_simulator_and_f103_pb1_bench",
            "notice": "2026-12-22 的 F103 台架记录显示 PB1 等效回环通过。R1 仍未做 PCB 板级验证，PA7 接线待实测。本次设备状态以当前页面的串口回读为准。工程对账示例使用教学文件，尚未验证同一产品的真实 CubeMX 与 STM32 EDA 工程。",
        },
        "board": {
            "part": "STM32F103C8T6",
            "boardName": "R1",
            "components": sorted(board.parts),
            "pins": board.pins,
            "headerPins": _header_pins(board),
            "signals": board.signals,
            "routes": board.routes,
            "reserved": [p for p in RESERVED_ORDER if p in RESERVED],
            "busy": cfg["busy_gpio"],
            "profile": cfg,
            "i2c": _i2c(board),
            "sensorLinesOpen": board.sensor_lines_open,
            "output": "PB0",
            "series": "R3 · 1 kΩ",
            "defaultInput": "PB1",
            "alternateInput": "PA7",
        },
        "firmware": {fw_id: dict(FIRMWARE_INFO[fw_id]) for fw_id in FIRMWARE_IDS},
        "analysis": analyses,
        "exports": exports,
        "demo": {
            "title": "四步回环",
            "note": "第 2、3 步的采样结果相同；把它们区分开来的，是你明确声明的 JP1 位置。",
            "steps": demo_steps,
        },
        "mcu": {
            "note": MCU_NOTE,
            "families": [dict(item) for item in MCU_FAMILIES],
        },
    }


def _asset(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


def _json_for_script(data) -> str:
    """JSON safe to embed inside a <script type="application/json"> element."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return text.replace("</", "<\\/")


def build_html(data=None) -> str:
    """Return the fully inline chat demo HTML."""
    if data is None:
        data = build_data()
    document = _asset("chat_template.html")
    replacements = {
        "/*@@CHAT_CSS@@*/": "\n".join(line.strip() for line in _asset("chat.css").splitlines() if line.strip()),
        "/*@@CHAT_DATA@@*/": _json_for_script(data),
        "/*@@CHAT_CORE@@*/": _asset("chat_core.js"),
        "/*@@CHAT_UI@@*/": "\n".join(line.lstrip() for line in _asset("chat_ui.js").splitlines()),
        "__CHAT_VERSION__": f"v{__version__}",
    }
    for token, value in replacements.items():
        if token not in document:
            raise ValueError(f"chat_template.html 缺少占位符 {token}")
        document = document.replace(token, value)
    if "@@CHAT_" in document or "__CHAT_VERSION__" in document:
        raise ValueError("chat_template.html 仍有未替换的占位符")
    return document


def write_demo(out_dir: Path = CHAT_DIR, check: bool = False) -> list[Path]:
    """Generate examples/chat/{index.html,chat-data.json}; optionally verify."""
    out_dir = Path(out_dir)
    data = build_data()
    html_text = build_html(data)
    json_text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    targets = [(out_dir / "index.html", html_text), (out_dir / "chat-data.json", json_text)]
    if check:
        stale = []
        for path, expected in targets:
            actual = path.read_text(encoding="utf-8") if path.is_file() else None
            if actual != expected:
                stale.append(path)
        if stale:
            raise ValueError("聊天演示已过期：" + ", ".join(str(p) for p in stale))
        return [p for p, _ in targets]
    out_dir.mkdir(parents=True, exist_ok=True)
    for path, text in targets:
        path.write_text(text, encoding="utf-8", newline="\n")
    return [p for p, _ in targets]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="构建 ChipPilot v1.2 工程对账与 R1 改脚实证演示")
    parser.add_argument("--out", type=Path, default=CHAT_DIR, help="输出目录（默认 examples/chat）")
    parser.add_argument("--check", action="store_true", help="只检查已生成的演示是否为最新")
    args = parser.parse_args(argv)
    try:
        files = write_demo(args.out, check=args.check)
    except ValueError as exc:
        print(f"未完成：{exc}")
        return 1
    if args.check:
        print("聊天演示已是最新：" + "、".join(str(p) for p in files))
    else:
        print("已生成聊天演示：")
        for path in files:
            print(f"  {path}  [{path.stat().st_size:,} 字节]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
