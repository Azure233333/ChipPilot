"""ChipPilot v0.3 hardware bridge.

Discover a real ChipPilot F103 device on a serial port, ask it to scan the
actual JP1 position, and read a real loopback measurement.  The wire protocol
is a tiny ASCII line protocol implemented by firmware/src/cp_link.c:

    CP:INFO    -> CP:INFO,PROTO=1,FW=0.3,DEV=ChipPilot-F103-R1,MCU=STM32F103C8T6,IN=PA7,UID=...
    CP:SCAN    -> CP:SCAN,ROUTE=2-3,PB1_HIGH=0,PA7_HIGH=6,ROUNDS=6
    CP:START   -> CP:START,OK=1
    CP:STATUS  -> CP:STATUS,RESULT=CP_PASS,CHECKS=10
    CP:PING    -> CP:PONG,OK=1

Detection only opens serial ports; it never flashes or modifies firmware.
No hardware response -> an honest "not found" result, never a fabricated one.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

VENDOR = Path(__file__).resolve().parent / "_vendor"
if str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

try:  # pyserial 3.5 is vendored under chippilot/_vendor/serial (BSD-3-Clause).
    import serial
    from serial.tools import list_ports
    SERIAL_IMPORT_ERROR = None
except Exception as exc:  # pragma: no cover - exercised only on broken installs
    serial = None
    list_ports = None
    SERIAL_IMPORT_ERROR = str(exc)

VERSION = "0.3"
BAUDRATE = 115200
PROTOCOL = 1
DEVICE_NAME = "ChipPilot-F103-R1"
TERMINAL_RESULTS = ("CP_PASS", "CP_HIGH_MISMATCH", "CP_LOW_MISMATCH")
VALID_ROUTES = ("1-2", "2-3", "open")
SCAN_ROUNDS = 6
CHECK_COUNT = 10


def is_virtual(port: str | None) -> bool:
    """A serial URL alone cannot establish a physical connection."""
    return bool(port and "://" in port)


class HardwareError(Exception):
    """Base error for hardware bridge failures."""


class DeviceTimeout(HardwareError):
    """The serial port answered but not within the allowed time."""


class DeviceProtocolError(HardwareError):
    """A response did not look like a ChipPilot v0.3 link protocol message."""


# --------------------------------------------------------------------- serial


def _require_serial():
    if serial is None:
        raise HardwareError("缺少串口库 pyserial（chippilot/_vendor/serial 未加载）: " + str(SERIAL_IMPORT_ERROR))


def _open(url: str):
    _require_serial()
    ser = serial.serial_for_url(url, baudrate=BAUDRATE, timeout=0.06, write_timeout=1.0)
    try:
        ser.reset_input_buffer()
    except Exception:
        pass
    return ser


def _close(ser):
    if ser is None:
        return
    try:
        ser.close()
    except Exception:
        pass


def list_serial_ports() -> list[dict]:
    """Return every serial port with a simple Bluetooth / USB classification."""
    _require_serial()
    result = []
    for info in list_ports.comports():
        device = str(getattr(info, "device", "") or "")
        desc = str(getattr(info, "description", "") or "")
        hwid = str(getattr(info, "hwid", "") or "")
        name = str(getattr(info, "name", "") or "")
        upper = (desc + " " + hwid + " " + name).upper()
        is_bt = ("BTHENUM" in upper) or ("BLUETOOTH" in upper) or ("蓝牙" in desc) or ("蓝牙" in name)
        vid = getattr(info, "vid", None)
        pid = getattr(info, "pid", None)
        is_usb = (not is_bt) and (bool(vid and pid) or "USB" in upper)
        kind = "bluetooth" if is_bt else ("usb-serial" if is_usb else "serial")
        result.append({
            "port": device,
            "description": desc,
            "hwid": hwid,
            "name": name,
            "kind": kind,
            "vid": ("%04X" % vid) if isinstance(vid, int) else None,
            "pid": ("%04X" % pid) if isinstance(pid, int) else None,
        })
    result.sort(key=lambda p: (0 if p["kind"] == "usb-serial" else 1, p["port"]))
    return result


_STLINK_PIDS = {
    "3748": "ST-Link/V2（SWD；通常无虚拟串口）",
    "374B": "ST-Link/V2-1（可能带虚拟串口）",
    "3744": "ST-Link/V2-1（可能带虚拟串口）",
    "374E": "ST-Link/V3（可能带虚拟串口）",
    "374F": "ST-Link/V3（可能带虚拟串口）",
    "3752": "ST-Link/V3（可能带虚拟串口）",
    "3754": "ST-Link/V3（可能带虚拟串口）",
}


def _registry_usb_devices():
    """Read present USB device instances from the Windows registry.

    No extra dependency; returns [] on non-Windows / when the registry is not
    accessible. Only used to tell ST-Link/DAPLink apart from serial ports.
    """
    if os.name != "nt":
        return []
    try:
        import winreg
    except Exception:
        return []
    out = []
    try:
        access = winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Enum\USB", 0, access)
    except OSError:
        return []
    try:
        count = winreg.QueryInfoKey(root)[0]
        for i in range(count):
            try:
                keyname = winreg.EnumKey(root, i)
            except OSError:
                break
            m = re.match(r"^VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})$", keyname)
            if not m:
                continue
            vid, pid = m.group(1).upper(), m.group(2).upper()
            try:
                sub = winreg.OpenKey(root, keyname)
                inst_count = winreg.QueryInfoKey(sub)[0]
            except OSError:
                continue
            for j in range(inst_count):
                try:
                    inst = winreg.EnumKey(sub, j)
                except OSError:
                    break
                values = {}
                try:
                    inst_key = winreg.OpenKey(sub, inst)
                    for name in ("FriendlyName", "DeviceDesc", "Service", "Mfg"):
                        try:
                            values[name] = winreg.QueryValueEx(inst_key, name)[0]
                        except OSError:
                            pass
                    winreg.CloseKey(inst_key)
                except OSError:
                    pass
                out.append({"vid": vid, "pid": pid, "instance": inst, **values})
            try:
                winreg.CloseKey(sub)
            except OSError:
                pass
    finally:
        try:
            winreg.CloseKey(root)
        except OSError:
            pass
    return out


def _friendly_usb_name(entry):
    name = str(entry.get("FriendlyName") or "").strip()
    if not name:
        desc = str(entry.get("DeviceDesc") or "")
        name = desc.rsplit(";", 1)[-1].strip()
    return name or "USB 设备"


def list_debug_probes(ports=None):
    """Return present USB debug probes (ST-Link / DAPLink / J-Link).

    Only reads enumeration metadata; never opens/controls a debug probe and
    never flashes. Serial ports are cross-referenced to indicate whether a
    virtual COM port is available for *that* probe.
    """
    ports = list_serial_ports() if ports is None else ports
    serial_vids = {(p.get("vid") or "").upper() for p in ports if p.get("kind") != "bluetooth"}
    serial_vids.discard("")
    probes = []
    seen = set()
    for entry in _registry_usb_devices():
        vid, pid = entry.get("vid", ""), entry.get("pid", "")
        name = _friendly_usb_name(entry)
        upper = (name + " " + str(entry.get("DeviceDesc") or "")).upper()
        kind = ""
        if vid == "0483" and ("STLINK" in upper or "ST-LINK" in upper or pid in _STLINK_PIDS):
            kind = "stlink"
            label = _STLINK_PIDS.get(pid, "ST-Link（型号未识别）")
        elif vid == "0D28" or "CMSIS-DAP" in upper or "DAPLINK" in upper or "MBED" in upper:
            kind = "daplink"
            label = "DAPLink / CMSIS-DAP（部分固件带虚拟串口）"
        elif vid == "1366" or "J-LINK" in upper:
            kind = "jlink"
            label = "J-Link（SWD/JTAG 调试器）"
        else:
            continue
        key = (kind, vid, pid, entry.get("instance", ""))
        if key in seen:
            continue
        seen.add(key)
        probes.append({
            "kind": kind,
            "label": label,
            "name": name,
            "vid": vid,
            "pid": pid,
            "instance": entry.get("instance", ""),
            "service": str(entry.get("Service") or ""),
            "has_comport": vid in serial_vids,
        })
    return probes


def _probe_display(p):
    return "%s（%s，VID:PID %s:%s）" % (p.get("label", p.get("kind")), p.get("name") or "未命名", p.get("vid"), p.get("pid"))


def _diagnose_ports(ports, probes, skipped=None):
    """Explain what was found and what to connect next; pure and testable."""
    usb_serial = [p for p in ports if p.get("kind") == "usb-serial"]
    skipped = skipped if skipped is not None else [p for p in ports if p.get("kind") == "bluetooth"]
    stlinks = [p for p in probes if p.get("kind") == "stlink"]
    daplinks = [p for p in probes if p.get("kind") == "daplink"]
    bluetooth_count = len(skipped)
    usb_names = "、".join(p["port"] for p in usb_serial)
    advice = []
    code = "no-device"
    title = "未发现串口或调试器"

    if stlinks and not usb_serial:
        p = stlinks[0]
        code = "stlink-no-serial"
        title = "发现 ST-Link，但没有可用串口"
        message = ("发现 %s，但当前没有可用的 USB 串口。"
                   "ST-Link 是 SWD 调试/烧录器，不是串口；ChipPilot 的实物检测只走 USART1（PA9/PA10），不能通过 SWD 读取。" % _probe_display(p))
        if p.get("pid") == "3748":
            message += "当前 PID 3748 是普通 ST-Link/V2，本身不提供虚拟串口。"
        message += "请另接 USB-TTL 到 PA9/PA10 做检测；ST-Link 可继续用于烧录。"
        if bluetooth_count:
            message += "（已跳过 %d 个蓝牙串口。）" % bluetooth_count
        advice = [
            "ST-Link 可继续用于烧录：用 Keil、STM32CubeProgrammer 或 pyOCD 通过 SWD 烧录 v0.3 固件（SWCLK→PA14、SWDIO→PA13、GND、3V3）；ChipPilot 本身不烧录。",
            "检测/实测需要另接 USB-TTL（CH340/CP2102/FT232 等）：PA9(TX)→USB-TTL 的 RX，PA10(RX)→USB-TTL 的 TX，GND 共地；使用 3.3V TTL。PA9/PA10 需要从开发板引出。",
            ("你当前这块是 ST-Link/V2（PID 3748），本身没有虚拟串口；无需在设备管理器里找它的 COM 口。"
             if p.get("pid") == "3748" else
             "如果它是带虚拟串口的 ST-Link（V2-1/V3）：确认 UART TX/RX 已接到目标 PA10/PA9，并在设备管理器里看到 COM 口。"),
            "接好 USB-TTL 后重新点「检测实物」；自动扫描失败时用 chat.cmd --serial-port COMx 指定端口。",
        ]
    elif stlinks and usb_serial:
        p = stlinks[0]
        code = "stlink-with-serial"
        title = "发现 ST-Link 与 USB 串口"
        message = ("发现 %s，以及 USB 串口 %s。请确认该串口是 USB-TTL 接到 PA9/PA10，或是带虚拟串口的 ST-Link；普通 ST-Link/V2 本身没有 COM 口，需要另接 USB-TTL。" % (_probe_display(p), usb_names))
        advice = [
            "点击「检测实物」让 ChipPilot 发送 CP:INFO；没有响应时检查 v0.3 固件、PA9/PA10 交叉接线与 GND 共地。",
            "普通 ST-Link/V2（PID 3748）只有 SWD；带 VCP 的型号才可能提供 COM 口。",
        ]
    elif daplinks and not usb_serial:
        p = daplinks[0]
        code = "daplink-no-serial"
        title = "发现 DAPLink，但没有可用串口"
        message = ("发现 %s，但当前没有可用的 USB 串口。部分 DAPLink 不带虚拟串口，或虚拟串口未接到目标 USART1；ChipPilot 检测走 UART（PA9/PA10），不走 SWD。" % _probe_display(p))
        message += "需要另接 USB-TTL 或使用带 VCP 且 UART 已接到 PA9/PA10 的 DAPLink。"
        advice = [
            "用 DAPLink 的 SWD 烧录 v0.3 固件（SWCLK→PA14、SWDIO→PA13、GND、3V3），检测需要其 UART（若带 VCP）或另接 USB-TTL。",
            "带虚拟串口的 DAPLink：确认 DAPLink TX→PA10、RX→PA9、GND 共地，设备管理器出现 COM 口后再检测。",
        ]
    elif usb_serial:
        code = "usb-serial-available"
        title = "发现 USB 串口"
        message = ("发现 USB 串口：%s。点击「检测实物」让 ChipPilot 发送 CP:INFO；若没有响应，请确认 v0.3 固件、PA9/PA10 交叉接线与 GND 共地。" % usb_names)
        advice = ["自动扫描失败时，可用 chat.cmd --serial-port COMx 指定端口；蓝牙串口默认跳过。"]
    elif bluetooth_count:
        code = "bluetooth-only"
        title = "只有蓝牙串口"
        message = ("没有发现 USB 串口或 ST-Link/DAPLink 调试器（已跳过 %d 个蓝牙串口）。"
                   "ChipPilot 只通过 UART 检测：请接 USB-TTL 到 PA9/PA10，或使用带虚拟串口的调试器；普通 ST-Link/V2 没有串口。" % bluetooth_count)
        advice = ["ST-Link/V2 仅 SWD，可烧录但不能作为 ChipPilot 检测串口；需要 USB-TTL（PA9/PA10/GND，3.3V TTL）。"]
    else:
        code = "no-serial"
        title = "没有发现串口或调试器"
        message = "没有发现任何串口或调试器。请插入 USB-TTL（PA9/PA10/GND）或带虚拟串口的调试器，并确认驱动已安装。"
        advice = ["ChipPilot 的「检测实物」走 UART（USART1 PA9/PA10，115200）；SWD 调试器（ST-Link/V2、DAPLink 无 VCP）不能直接当串口用。"]

    return {
        "code": code,
        "title": title,
        "message": message,
        "advice": advice,
        "usb_serial": [{"port": p.get("port"), "description": p.get("description"), "vid": p.get("vid"), "pid": p.get("pid")} for p in usb_serial],
        "bluetooth_skipped": bluetooth_count,
        "probes": probes,
    }


def diagnose_hardware(port=None, include_all=False):
    """Read-only port/probe diagnosis. Never opens a serial port or flashes."""
    ports = list_serial_ports()
    probes = list_debug_probes(ports)
    candidates, skipped = _pick_candidates(ports, explicit=port, include_all=include_all)
    diag = _diagnose_ports(ports, probes, skipped=skipped)
    return {
        "ports": ports,
        "candidates": candidates,
        "skipped": skipped,
        "probes": probes,
        "usb_serial": diag["usb_serial"],
        "diagnosis": {k: diag[k] for k in ("code", "title", "message", "advice")},
        "code": diag["code"],
        "title": diag["title"],
        "message": diag["message"],
        "advice": diag["advice"],
        "found": False,
        "simulated": False,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


def _pick_candidates(ports, explicit=None, include_all=False):
    """Select ports worth probing; Bluetooth ports are skipped by default."""
    if explicit:
        return ([{"port": explicit, "description": "手动指定", "hwid": "", "name": "", "kind": "explicit",
                  "vid": None, "pid": None}], [])
    candidates, skipped = [], []
    for port in ports:
        if port["kind"] == "bluetooth":
            if include_all:
                candidates.append(port)
            else:
                skipped.append({**port, "reason": "蓝牙串口，默认跳过"})
        else:
            candidates.append(port)
    return candidates, skipped


# --------------------------------------------------------------------- protocol


def parse_message(text: str):
    """Parse one `CP:...` line; return None for noise/echo/non-protocol text."""
    text = str(text or "").strip()
    if not text.startswith("CP:"):
        return None
    parts = text[3:].split(",")
    kind = parts[0].strip().upper()
    if not kind:
        return None
    fields = {}
    for part in parts[1:]:
        if "=" in part:
            key, value = part.split("=", 1)
            key = key.strip().upper()
            if key in fields:
                raise DeviceProtocolError("串口回复包含重复字段：" + key)
            fields[key] = value.strip()
    return {"kind": kind, "fields": fields, "raw": text}


def _route_from_counts(pb1_high: int, pa7_high: int, rounds: int) -> str:
    good = max(1, rounds - 1)
    if pb1_high >= good and pa7_high >= good:
        return "both"
    if pb1_high <= 1 and pa7_high <= 1:
        return "open"
    if pb1_high >= good and pa7_high <= 1:
        return "1-2"
    if pa7_high >= good and pb1_high <= 1:
        return "2-3"
    return "uncertain"


def _read_message(ser, deadline: float, kind: str | None = None, required=(), timeout_error: str | None = None):
    buffer = bytearray()
    while time.monotonic() < deadline:
        chunk = ser.read(256)
        if chunk:
            buffer.extend(chunk)
        if len(buffer) > 1024:
            raise DeviceProtocolError("串口回复过长，未收到完整换行符")
        while b"\n" in buffer:
            raw_line, _, buffer = buffer.partition(b"\n")
            message = parse_message(raw_line.decode("ascii", "replace"))
            if message is None:
                continue
            if message["kind"] == "ERR":
                code = message["fields"].get("CODE", "UNKNOWN")
                raise DeviceProtocolError("设备返回错误：" + code)
            if kind and message["kind"] != kind:
                continue
            if any(key not in message["fields"] for key in required):
                continue
            return message
    raise DeviceTimeout(timeout_error or "设备没有在预期时间内回复")


def _command(ser, command: str, kind: str, required=(), timeout: float = 0.6):
    try:
        ser.reset_input_buffer()
    except Exception:
        pass
    ser.write((command + "\r\n").encode("ascii"))
    ser.flush()
    return _read_message(ser, time.monotonic() + timeout, kind=kind, required=required,
                         timeout_error="未收到设备响应（%s）" % command)


def _read_info(ser):
    last_error = None
    for attempt in range(3):
        try:
            message = _command(ser, "CP:INFO", "INFO", required=("PROTO", "FW", "DEV", "MCU", "IN"),
                               timeout=0.38)
            fields = message["fields"]
            if fields["DEV"] != DEVICE_NAME or fields["MCU"] != "STM32F103C8T6":
                raise DeviceProtocolError("设备型号不匹配，需要 ChipPilot-F103-R1 / STM32F103C8T6")
            if fields["IN"] not in ("PB1", "PA7") or not fields["FW"]:
                raise DeviceProtocolError("设备固件标识或读取脚无效，需要 PB1 / PA7")
            try:
                protocol = int(fields.get("PROTO", "0"))
            except ValueError:
                raise DeviceProtocolError("设备协议版本无效")
            if protocol != PROTOCOL:
                raise DeviceProtocolError("设备协议版本不匹配：%s（需要 %s）" % (protocol, PROTOCOL))
            return {
                "name": fields.get("DEV"),
                "firmware": fields.get("FW"),
                "protocol": protocol,
                "mcu": fields.get("MCU"),
                "input": fields.get("IN"),
                "uid": fields.get("UID", ""),
                "raw": fields,
            }
        except DeviceTimeout as exc:
            last_error = exc
            time.sleep(0.12)
            continue
    if last_error is not None:
        raise last_error
    raise DeviceTimeout("未收到 CP:INFO 回复")


def _read_status(ser) -> dict:
    message = _command(ser, "CP:STATUS", "STATUS", required=("RESULT", "CHECKS"), timeout=0.5)
    fields = message["fields"]
    try:
        checks = int(fields["CHECKS"])
    except ValueError:
        raise DeviceProtocolError("CP:STATUS.CHECKS 不是整数")
    result = fields["RESULT"].upper()
    # CP_Start begins low. Even samples are high, odd samples are low.
    valid = {
        "IDLE": checks == 0,
        "RUNNING": 0 <= checks < CHECK_COUNT,
        "CP_PASS": checks == CHECK_COUNT,
        "CP_HIGH_MISMATCH": checks in range(2, CHECK_COUNT + 1, 2),
        "CP_LOW_MISMATCH": checks in range(1, CHECK_COUNT + 1, 2),
    }
    if not valid.get(result):
        raise DeviceProtocolError("状态与采样数不符：%s / %s" % (result, checks))
    return {"result": result, "checks": checks}


def _wait_idle(ser, seconds: float = 2.5) -> dict:
    deadline = time.monotonic() + seconds
    while True:
        status = _read_status(ser)
        if status["result"] != "RUNNING":
            return status
        if time.monotonic() >= deadline:
            raise HardwareError("设备仍在运行上一次回环测试，请稍后再试")
        time.sleep(0.08)


def _scan(ser) -> dict:
    message = _command(ser, "CP:SCAN", "SCAN", required=("ROUTE", "PB1_HIGH", "PA7_HIGH", "ROUNDS"),
                       timeout=2.5)
    fields = message["fields"]
    try:
        rounds = int(fields["ROUNDS"])
        pb1_high = int(fields["PB1_HIGH"])
        pa7_high = int(fields["PA7_HIGH"])
    except ValueError:
        raise DeviceProtocolError("CP:SCAN 的计数不是整数")
    if rounds != SCAN_ROUNDS or not (0 <= pb1_high <= rounds) or not (0 <= pa7_high <= rounds):
        raise DeviceProtocolError("CP:SCAN 的计数超出范围")
    reported = fields.get("ROUTE", "").lower()
    derived = _route_from_counts(pb1_high, pa7_high, rounds)
    return {
        "route": derived,
        "reportedRoute": reported,
        "countsConsistent": reported == derived,
        "pb1High": pb1_high,
        "pa7High": pa7_high,
        "rounds": rounds,
        "valid": derived in VALID_ROUTES and reported == derived,
    }


def _start_and_read(ser, timeout: float = 4.5) -> dict:
    started = _command(ser, "CP:START", "START", required=("OK",), timeout=0.8)
    if started["fields"].get("OK") != "1":
        raise DeviceProtocolError("设备没有接受 CP:START")
    deadline = time.monotonic() + timeout
    saw_running = False
    while time.monotonic() < deadline:
        status = _read_status(ser)
        result = status["result"]
        if result == "RUNNING":
            saw_running = True
        elif result in TERMINAL_RESULTS:
            return {"result": result, "checks": status["checks"], "sawRunning": saw_running}
        elif result == "IDLE":
            raise DeviceProtocolError("回环中断，设备已回到 IDLE，未取得实测结果")
        time.sleep(0.07)
    raise DeviceTimeout("回环测试没有在 %.1f 秒内完成（最后结果可能仍是 RUNNING）" % timeout)


def _describe_check(device: dict, scan: dict, measured: dict | None = None) -> str:
    text = "已连接 %s（%s，FW %s，固件读取脚 %s）" % (
        device.get("name", "?"), device.get("mcu", "?"), device.get("firmware", "?"), device.get("input", "?"))
    route = scan.get("route")
    if not scan["countsConsistent"]:
        text += "；JP1 回报与计数矛盾，已暂停同步与回环"
    elif route in ("1-2", "2-3"):
        text += "；JP1 扫描为 %s" % route
    elif route == "open":
        text += "；JP1 扫描为 open（断路）"
    elif route == "both":
        text += "；扫描到 PB1 与 PA7 都跟随输出（可能两组同时短接/短接异常）"
    else:
        text += "；JP1 扫描结果不确定"
    if measured:
        text += "；回环实测 %s（%s 次）" % (measured.get("result"), measured.get("checks"))
    return text


# --------------------------------------------------------------------- detection


def _probe_port(url: str, measure: bool) -> dict:
    ser = _open(url)
    try:
        # USB-UART bridges may reset the MCU on DTR; give it a moment to boot.
        if "://" not in url:
            time.sleep(0.16)
        info = _read_info(ser)
        _wait_idle(ser)
        scan = _scan(ser)
        status = _read_status(ser)
        if status["result"] != "IDLE":
            raise DeviceProtocolError("扫描后未回到 IDLE，拒绝使用上一次回环结果")
        result = {
            "found": True,
            "simulated": is_virtual(url),
            "port": url,
            "device": info,
            "scan": scan,
            "status": status,
            "measured": None,
        }
        if measure and scan["valid"]:
            measured = _start_and_read(ser)
            result["measured"] = measured
            result["status"] = {key: measured[key] for key in ("result", "checks")}
        result["message"] = _describe_check(info, scan, result["measured"])
        return result
    finally:
        _close(ser)


def _base_result() -> dict:
    return {
        "found": False,
        "simulated": False,
        "checkedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "port": None,
        "device": None,
        "scan": None,
        "status": None,
        "measured": None,
        "candidates": [],
        "skipped": [],
        "ports": [],
        "errors": [],
        "message": "",
    }


def _discover(port=None, include_all=False, measure=False) -> dict:
    result = _base_result()
    result["simulated"] = is_virtual(port)
    _require_serial()
    ports = []
    if port:
        candidates = [{"port": port, "description": "手动指定", "hwid": "", "name": "", "kind": "explicit",
                       "vid": None, "pid": None}]
        skipped = []
    else:
        ports = list_serial_ports()
        result["ports"] = ports
        candidates, skipped = _pick_candidates(ports, include_all=include_all)
        result["skipped"] = skipped
    result["candidates"] = candidates

    if not candidates:
        diag = diagnose_hardware(port=port, include_all=include_all)
        result["ports"] = diag["ports"]
        result["probes"] = diag["probes"]
        result["diagnosis"] = diag["diagnosis"]
        result["message"] = diag["diagnosis"]["message"]
        result["advice"] = diag["diagnosis"]["advice"]
        result["skipped"] = diag["skipped"]
        return result

    for candidate in candidates:
        url = candidate["port"]
        try:
            probed = _probe_port(url, measure=measure)
            result.update(probed)
            return result
        except Exception as exc:  # keep trying other candidate ports
            result["errors"].append({"port": url, "error": str(exc)})

    tried = "、".join(c["port"] for c in candidates)
    hint = ""
    if result["errors"]:
        hint = "（%s）" % result["errors"][-1]["error"]
    result["message"] = ("尝试了 %s，但没有找到响应 ChipPilot v0.3 协议的设备%s。"
                         "请确认 v0.3 串口固件已烧录、PA9/PA10 与 USB-TTL 已正确连接，或用 --serial-port 指定端口。"
                         % (tried, hint))
    probes = list_debug_probes(ports)
    if probes:
        result["probes"] = probes
        diag = _diagnose_ports(ports, probes, skipped)
        result["diagnosis"] = {k: diag[k] for k in ("code", "title", "message", "advice")}
        result["advice"] = diag["advice"]
        stlinks = [p for p in probes if p.get("kind") == "stlink"]
        usb_serial = [p for p in ports if p.get("kind") == "usb-serial"]
        if stlinks and not usb_serial:
            result["message"] += (" 另发现 %s，但 ST-Link 是 SWD 调试器、当前没有虚拟串口，"
                                  "不能作为 ChipPilot 的检测串口；需要另接 USB-TTL 到 PA9/PA10。" % _probe_display(stlinks[0]))
    return result


def detect_hardware(port=None, include_all=False) -> dict:
    """Find a ChipPilot device and scan its real JP1 wiring (does not run a test)."""
    try:
        return _discover(port=port, include_all=include_all, measure=False)
    except HardwareError as exc:
        result = _base_result()
        result["message"] = str(exc)
        return result


def measure_hardware(port=None, include_all=False) -> dict:
    """Find a device, scan its real JP1 wiring, then run and read a real loopback test."""
    try:
        return _discover(port=port, include_all=include_all, measure=True)
    except HardwareError as exc:
        result = _base_result()
        result["message"] = str(exc)
        return result


# --------------------------------------------------------------------- CLI


def _print_human(result: dict) -> None:
    if result.get("found"):
        print(("模拟设备（非实物）：" if result["simulated"] else "已检测到实物：") + result.get("message", ""))
        device = result.get("device") or {}
        print("  端口: %s" % result.get("port"))
        print("  设备: %s / %s / FW %s / 协议 %s" % (device.get("name"), device.get("mcu"),
                                                   device.get("firmware"), device.get("protocol")))
        print("  UID: %s" % (device.get("uid") or "—"))
        scan = result.get("scan") or {}
        print("  JP1 扫描: %s（PB1 高 %s / PA7 高 %s，共 %s 轮）" % (
            scan.get("route"), scan.get("pb1High"), scan.get("pa7High"), scan.get("rounds")))
        measured = result.get("measured")
        if measured:
            print("  回环实测: %s / %s 次" % (measured.get("result"), measured.get("checks")))
        elif not scan.get("valid"):
            print("  回环已暂停，请断电核对接线。")
        else:
            print("  回环实测: 未运行（加 --measure 运行）")
    else:
        print("未检测到 ChipPilot 实物：" + result.get("message", ""))
        for item in result.get("errors", []):
            print("  尝试 %s: %s" % (item.get("port"), item.get("error")))
    for item in result.get("skipped", []):
        print("  跳过 %s: %s" % (item.get("port"), item.get("reason", "")))


def _print_diagnosis(result: dict) -> None:
    print("连接诊断：%s" % (result.get("title") or "串口 / 调试器"))
    print("  " + (result.get("message") or ""))
    for p in result.get("ports", []):
        print("  串口 %s: %s [%s]" % (p.get("port"), p.get("description") or p.get("name") or "", p.get("kind")))
    for p in result.get("probes", []):
        print("  调试器: %s / %s / VID:PID %s:%s / VCP=%s" % (
            p.get("label"), p.get("name"), p.get("vid"), p.get("pid"), "是" if p.get("has_comport") else "否"))
    for item in result.get("advice", []):
        print("  - " + item)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="检测 ChipPilot F103 实物（串口 / USB-TTL）")
    parser.add_argument("--port", "--serial-port", help="串口名或 pyserial URL，例如 COM5 或 socket://127.0.0.1:9401；不填则自动扫描")
    parser.add_argument("--all-ports", action="store_true", help="把蓝牙等非常规串口也纳入尝试")
    parser.add_argument("--measure", action="store_true", help="检测后运行一次回环实测")
    parser.add_argument("--diagnose", action="store_true", help="只读诊断：列出串口、ST-Link/DAPLink 与连接建议（不检测/不烧录）")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON")
    args = parser.parse_args(argv)
    if args.diagnose:
        result = diagnose_hardware(args.port, args.all_ports)
        if args.json:
            print(json.dumps(result, ensure_ascii=True, indent=2))
        else:
            _print_diagnosis(result)
        return 0
    result = measure_hardware(args.port, args.all_ports) if args.measure else detect_hardware(args.port, args.all_ports)
    if args.json:
        print(json.dumps(result, ensure_ascii=True, indent=2))
    else:
        _print_human(result)
    if not result.get("found"):
        return 1
    return 2 if args.measure and result.get("measured") is None else 0


if __name__ == "__main__":
    raise SystemExit(main())
