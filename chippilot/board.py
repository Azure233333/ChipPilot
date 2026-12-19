"""Read the EasyEDA Pro v2 netlist and the separate external U1 map."""
import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NETLIST = ROOT / "hardware" / "ChipPilot-netlist.json"
PINMAP = ROOT / "hardware" / "ChipPilot-pinmap.json"
PROFILE = ROOT / "config" / "board.json"
HEADER = ROOT / "firmware" / "include" / "cp_map.h"
PACKAGE = ROOT / "hardware" / "lqfp48.json"

# Deliberately narrow electrical contract. Unknown hardware never generates C.
R1 = {
    "J1": ("GND", "3V3", "I2C1_SCL", "I2C1_SDA"),
    "J2": ("PROBE_OUT", "PROBE_IN", "PROBE_ALT"),
    "JP1": ("PROBE_IN", "LOOP_R", "PROBE_ALT"),
    "JP2": ("I2C1_SCL", "SENS_SCL"),
    "JP3": ("I2C1_SDA", "SENS_SDA"),
    "R3": ("PROBE_OUT", "LOOP_R"),
    "R1": ("3V3", "I2C1_SCL"),
    "R2": ("3V3", "I2C1_SDA"),
    "C1": ("3V3", "GND"), "C2": ("3V3", "GND"), "C3": ("3V3", "GND"),
    "U2": ("GND", "3V3", "I2C1_SCL", "I2C1_SDA"),
    "U3": ("", "3V3", "SENS_SCL", "SENS_SDA", "GND", ""),
}
ROLES = {
    "PROBE_OUT": "output_push_pull_initial_low",
    "PROBE_IN": "input_pulldown_default",
    "PROBE_ALT": "input_pulldown_alternate",
    "I2C1_SCL": "I2C1_SCL", "I2C1_SDA": "I2C1_SDA",
}
POWER = {
    "GND": {"VSSA", "VSS_1", "VSS_2", "VSS_3"},
    "3V3": {"VDDA", "VDD_1", "VDD_2", "VDD_3"},
}
RESERVED = {"PA13", "PA14", "PA15", "PB3", "PB4", "PB2", "PA11", "PA12"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, f"JSON 键重复 {k}")
        result[k] = v
    return result


def load(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    require(isinstance(data, dict), "JSON 根节点必须是对象")
    return data


def read_netlist(path):
    data = load(path)
    require(data.get("version") == "2.0.0", "仅支持本项目使用的 2.0.0 网表")
    parts = {}
    for c in data["components"].values():
        props = c["props"]
        ref = props["Designator"]
        require(isinstance(ref, str) and ref and ref not in parts, f"位号缺失或重复 {ref}")
        pins = {}
        for key, pin in c["pinInfoMap"].items():
            number = pin["number"]
            require(number == key and key not in pins, f"{ref}.{key} 脚号冲突")
            require(isinstance(pin["net"], str) and isinstance(pin["name"], str),
                    f"{ref}.{key} 缺少网络名或引脚名")
            pins[key] = (pin["name"], pin["net"])
        parts[ref] = {"pins": pins, "value": props.get("Value", ""),
                      "part": props.get("Manufacturer Part", "")}
    return parts


def snapshot(netlist, pinmap):
    """A comparison does not imply that either side may drive a pin."""
    result = {}
    for ref, component in read_netlist(netlist).items():
        result[ref] = [component["part"], component["value"]]
        for num, pair in component["pins"].items():
            result[f"{ref}.{num}"] = list(pair)
    u1 = load(pinmap)
    result["external"] = [u1["designator"], u1["part"], u1["package"]]
    for p in u1["pins"]:
        key = f"external.{p['pin']}"
        require(key not in result, f"封装脚号重复 {key}")
        result[key] = [p[k] for k in ("name", "header", "net", "role")]
    for ref, states in u1["jumper_settings"].items():
        for pos, target in states.items():
            result[f"{ref}@{pos}"] = [target]
    return result


def compare(old, new):
    return [{"key": key, "kind": "新增" if key not in old else "删除" if key not in new else "变更",
             "before": old.get(key), "after": new.get(key)}
            for key in sorted(set(old) | set(new)) if old.get(key) != new.get(key)]


def validate_netlist(parts):
    missing, extra = set(R1) - parts.keys(), parts.keys() - set(R1)
    require(not missing and not extra,
            f"超出 R1 拓扑，缺失 {sorted(missing)}，新增 {sorted(extra)}。请先比较并人工审查")
    for ref, nets in R1.items():
        expected = {str(i): net for i, net in enumerate(nets, 1)}
        observed = {k: v[1] for k, v in parts[ref]["pins"].items()}
        require(expected == observed, f"{ref} 接线不符合 R1，期望 {expected}，读到 {observed}")
    for ref, labels, model in (("U2", ["GND", "VCC", "SCL", "SDA"], "HS96L03W2C03"),
                               ("U3", ["NC", "VDD", "SCL", "SDA", "GND", "NC"], "AHT20")):
        require(parts[ref]["part"] == model, f"{ref} 型号变化，需核对封装与电源极性")
        for i, name in enumerate(labels, 1):
            require(parts[ref]["pins"][str(i)][0] == name, f"{ref}.{i} 管脚功能变更")
    for ref, value in {"R3": "1kΩ", "R1": "4.7kΩ", "R2": "4.7kΩ",
                       "C1": "10uF", "C2": "100nF", "C3": "100nF"}.items():
        require(parts[ref]["value"] == value, f"{ref} 数值需复核，R1 图纸标为 {value}")


def gpio_ok(name):
    return (isinstance(name, str) and re.fullmatch(r"P[AB](?:[0-9]|1[0-5])", name)
            and name not in RESERVED)


def read_profile(path=PROFILE):
    cfg = load(path)
    require(set(cfg) == {"busy_gpio", "jp2", "jp3", "oled_candidates_7bit", "sensor_7bit"},
            "板级配置键不完整或存在未知键")
    busy = cfg["busy_gpio"]
    require(isinstance(busy, list) and all(isinstance(x, str) and
            re.fullmatch(r"P[A-D](?:[0-9]|1[0-5])", x) for x in busy), "busy_gpio 格式错误")
    require(all(cfg[k] in ("1-2", "open") for k in ("jp2", "jp3")), "传感器跳帽状态无效")
    candidates = cfg["oled_candidates_7bit"]
    require(isinstance(candidates, list) and len(candidates) == 2, "需提供两个 OLED 候选地址")
    addresses = candidates + [cfg["sensor_7bit"]]
    require(all(isinstance(x, str) and re.fullmatch(r"0x[0-9a-fA-F]{2}", x) and
                8 <= int(x, 16) <= 0x77 for x in addresses), "需填写有效 7 位十六进制地址")
    require(len(set(map(lambda x: int(x, 16), addresses))) == 3, "I²C 地址冲突")
    return cfg


@dataclass
class Board:
    pins: list
    signals: dict
    routes: dict
    cfg: dict
    parts: dict

    @property
    def sensor_lines_open(self):
        return [k.upper() for k in ("jp2", "jp3") if self.cfg[k] == "open"]

    def route(self, position):
        require(position in self.routes, "需明确指定 JP1 为 1-2、2-3 或 open")
        return self.routes[position]


def read_board(netlist=NETLIST, pinmap=PINMAP, profile=PROFILE):
    parts = read_netlist(netlist)
    validate_netlist(parts)
    cfg = read_profile(profile)
    mcu, package = load(pinmap), load(PACKAGE)
    require((mcu["designator"], mcu["part"], mcu["package"], mcu["location"]) ==
            ("U1", "STM32F103C8T6", "LQFP48", "external_development_board"),
            "本版仅支持外接 U1 STM32F103C8T6 / LQFP48")
    signals, used, power = {}, set(), {k: set() for k in POWER}
    require(isinstance(mcu["pins"], list), "缺少 U1 引脚数组")
    for row in mcu["pins"]:
        pin, name, net = row["pin"], row["name"], row["net"]
        require(isinstance(name, str) and type(pin) is int and package.get(name) == pin,
                f"U1.{pin} 与 {name} 的封装脚号不符")
        require(pin not in used, f"U1.{pin} / {name} 重复占用")
        used.add(pin)
        header, num = row["header"].split(".")
        require(header in ("J1", "J2") and num in parts[header]["pins"] and
                parts[header]["pins"][num][1] == net, f"{row['header']} 与 {net} 不一致")
        if net in POWER:
            require(name in POWER[net] and row["role"] == "on_dev_board_power_reference",
                    f"{name} 电源映射异常")
            power[net].add(name)
            continue
        require(gpio_ok(name), f"{name} 为保留脚或不支持的 GPIO")
        require(name not in cfg["busy_gpio"], f"{name} 已被开发板占用")
        require(net in ROLES and net not in signals and row["role"] == ROLES[net],
                f"{net} 信号重复或方向异常")
        signals[net] = name
    require(power == POWER and set(signals) == set(ROLES), "U1 电源参考或信号映射不完整")
    require((signals["I2C1_SCL"], signals["I2C1_SDA"]) == ("PB6", "PB7"),
            "R1 只支持 I2C1 默认 PB6/PB7，未实现重映射")
    # Follow the two outside contacts through actual net names to the MCU.
    jp1 = parts["JP1"]["pins"]
    routes = {"1-2": signals[jp1["1"][1]], "2-3": signals[jp1["3"][1]], "open": None}
    jumpers = {"JP1": routes}
    for ref in ("JP2", "JP3"):
        jumpers[ref] = {"1-2": [parts[ref]["pins"][i][1] for i in ("1", "2")]}
    require(mcu["jumper_settings"] == jumpers, "跳帽定义与网表、U1 映射不一致")
    return Board(sorted(mcu["pins"], key=lambda p: p["pin"]), signals, routes, cfg, parts)
