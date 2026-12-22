"""Compare a managed HAL header with the selected R1 wiring."""
import difflib
import re
from dataclasses import dataclass
from pathlib import Path

from .board import HEADER, gpio_ok, require


@dataclass(frozen=True)
class Firmware:
    output: str
    default: str
    alternate: str
    active: str

    def __post_init__(self):
        names = (self.output, self.default, self.alternate)
        require(all(gpio_ok(p) and p not in {"PB6", "PB7"} for p in names),
                "固件使用保留引脚、I²C 引脚或不支持的 GPIO")
        require(len(set(names)) == 3 and self.active in names[1:], "固件 GPIO 重复或读取脚未初始化")

    @classmethod
    def from_board(cls, board, position):
        active = board.route(position)
        require(active is not None, "JP1 断路，请先核对接线，不生成修改")
        return cls(board.signals["PROBE_OUT"], board.route("1-2"), board.route("2-3"), active)

    def render(self):
        lines = ["#ifndef CP_MAP_H", "#define CP_MAP_H",
                 "/* ChipPilot v0.2 / STM32F103C8T6 / review before use */"]
        for key, pin in (("OUT", self.output), ("DEFAULT", self.default),
                         ("ALT", self.alternate), ("IN", self.active)):
            lines.extend([f"#define CP_{key}_PORT GPIO{pin[1]}",
                          f"#define CP_{key}_PIN GPIO_PIN_{pin[2:]}"])
        return "\n".join(lines + ["#endif", ""])

    @classmethod
    def read(cls, path=HEADER):
        body = Path(path).read_text(encoding="utf-8-sig")
        values = []
        for key in ("OUT", "DEFAULT", "ALT", "IN"):
            port = re.search(rf"^#define CP_{key}_PORT GPIO([AB])$", body, re.M)
            pin = re.search(rf"^#define CP_{key}_PIN GPIO_PIN_(\d+)$", body, re.M)
            require(port and pin, f"无法读取 CP_{key}，仅支持本版生成的 cp_map.h")
            values.append(f"P{port[1]}{pin[1]}")
        result = cls(*values)
        require(body == result.render(), "非标准 cp_map.h，有手写内容，停止自动处理")
        return result

    def wiring(self):
        return self.output, self.default, self.alternate


def simulate(board, position, fw):
    """An ideal pulldown model, with no assumptions about other topologies."""
    expected = Firmware.from_board(board, "1-2")
    if fw.wiring() != expected.wiring():
        return {"result": "UNKNOWN", "checks": 0, "samples": []}
    connected = board.route(position) == fw.active
    samples = []
    for i in range(10):
        level = i % 2
        read = level if connected else 0
        samples.append([level, read])
        if level != read:
            return {"result": "CP_HIGH_MISMATCH", "checks": i + 1, "samples": samples}
    return {"result": "CP_PASS", "checks": 10, "samples": samples}


def analyze(board, position, fw):
    target = board.route(position)
    patch = ""
    if target is None:
        state = "OPEN"
        advice = "JP1 已声明为断开。先断电检查跳帽和 R3，软件改脚无法接通断路。"
    else:
        proposal = Firmware.from_board(board, position)
        patch = "".join(difflib.unified_diff(
            fw.render().splitlines(True), proposal.render().splitlines(True),
            "a/firmware/include/cp_map.h", "b/firmware/include/cp_map.h", n=2))
        if not patch:
            state, advice = "MATCH", "固件与声明接线一致，仍需实测确认。"
        elif fw.wiring() != proposal.wiring():
            state = "REMAP"
            advice = "GPIO 初始化映射变化，旧程序行为无法可靠预测。先核对板载负载及方向，再审查差异。"
        else:
            state = "CHANGE"
            advice = f"固件仍读 {fw.active}，JP1 已选择 {target}。保留两个下拉输入，仅修改采样端口和位号。"
    return {
        "state": state, "position": position, "output": board.signals["PROBE_OUT"],
        "connected": target, "reads": fw.active, "advice": advice,
        "prediction": simulate(board, position, fw), "patch": patch,
    }


def report(board, fw, position, demo=False):
    record = {
        "mode": "demo" if demo else "check", "evidence": "offline_model_only",
        "part": "STM32F103C8T6", "components": sorted(board.parts),
        "pins": board.pins, "profile": board.cfg, "sensor_lines_open": board.sensor_lines_open,
        "current": analyze(board, position, fw), "steps": [],
    }
    if demo:
        require(fw == Firmware.from_board(board, "1-2"), "演示须从 JP1 1-2 对应的标准固件开始")
        changed = Firmware.from_board(board, "2-3")
        for title, pos, variant in (("正常回环", "1-2", fw), ("拔下跳帽", "open", fw),
                                    ("改脚，旧固件", "2-3", fw), ("改脚，新固件", "2-3", changed)):
            case = analyze(board, pos, variant)
            record["steps"].append({"title": title, **case})
    return record
