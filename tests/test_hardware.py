import json
import os
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from chippilot import hardware
from chippilot.hardware import (
    DeviceProtocolError,
    DeviceTimeout,
    _pick_candidates,
    _route_from_counts,
    detect_hardware,
    measure_hardware,
    parse_message,
)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.fake_device import FakeChipPilotDevice, FakeDeviceServer  # noqa: E402


def unused_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class ProtocolTests(unittest.TestCase):
    def test_reject_duplicate_fields_and_invalid_counts(self):
        with self.assertRaises(DeviceProtocolError):
            parse_message("CP:STATUS,CHECKS=3,checks=10")
        for result, count in (("CP_PASS", 9), ("IDLE", 2), ("CP_LOW_MISMATCH", 2),
                              ("CP_HIGH_MISMATCH", 1), ("RUNNING", -1), ("UNKNOWN", 0)):
            msg = {"fields": {"RESULT": result, "CHECKS": str(count)}}
            with mock.patch.object(hardware, "_command", return_value=msg), self.assertRaises(DeviceProtocolError):
                hardware._read_status(None)

    def test_invalid_scan_cannot_start_loopback(self):
        with mock.patch.object(hardware, "_open"), mock.patch.object(hardware, "_read_info", return_value={}), \
                mock.patch.object(hardware, "_wait_idle"), mock.patch.object(hardware, "_read_status", return_value={"result": "IDLE"}), \
                mock.patch.object(hardware, "_start_and_read") as start:
            for pb1, pa7, reported in [(6, 6, "both"), (3, 3, "uncertain"), (6, 0, "2-3")]:
                fields = {"ROUTE": reported, "PB1_HIGH": str(pb1), "PA7_HIGH": str(pa7), "ROUNDS": "6"}
                with mock.patch.object(hardware, "_command", return_value={"fields": fields}):
                    r = hardware._probe_port("socket://127.0.0.1:1", True)
                    self.assertFalse(r["scan"]["valid"])
                    self.assertIsNone(r["measured"])
                    self.assertTrue(r["simulated"])
            start.assert_not_called()

    def test_wrong_board_or_input_rejected_before_scan(self):
        for key, value in (("IN", "OTHER"), ("DEV", "ChipPilot-other"), ("MCU", "STM32F407VGT6")):
            fields = dict(IN="PB1", DEV="ChipPilot-F103-R1", MCU="STM32F103C8T6", PROTO="1", FW="0.3")
            fields[key] = value
            with mock.patch.object(hardware, "_command", return_value={"fields": fields}), self.assertRaises(DeviceProtocolError):
                hardware._read_info(None)

    def test_physical_port_not_marked_simulated(self):
        self.assertFalse(hardware.is_virtual("COM3"))
        self.assertFalse(hardware.is_virtual("/dev/ttyUSB0"))
        self.assertTrue(hardware.is_virtual("socket://127.0.0.1:9422"))

    def test_parse_message(self):
        msg = parse_message("CP:INFO,PROTO=1,FW=0.3,DEV=ChipPilot-F103-R1,IN=PA7,UID=ABC")
        self.assertEqual(msg["kind"], "INFO")
        self.assertEqual(msg["fields"]["PROTO"], "1")
        self.assertEqual(msg["fields"]["IN"], "PA7")
        self.assertEqual(msg["fields"]["DEV"], "ChipPilot-F103-R1")
        self.assertIsNone(parse_message("random log line"))
        # A bare echo still parses, but callers require the key fields before accepting it.
        self.assertEqual(parse_message("CP:INFO")["fields"], {})
        err = parse_message("CP:ERR,CODE=BUSY")
        self.assertEqual(err["kind"], "ERR")
        self.assertEqual(err["fields"]["CODE"], "BUSY")

    def test_counts_to_route(self):
        self.assertEqual(_route_from_counts(6, 0, 6), "1-2")
        self.assertEqual(_route_from_counts(0, 6, 6), "2-3")
        self.assertEqual(_route_from_counts(0, 0, 6), "open")
        self.assertEqual(_route_from_counts(6, 6, 6), "both")
        self.assertEqual(_route_from_counts(3, 3, 6), "uncertain")
        self.assertEqual(_route_from_counts(1, 0, 6), "open")
        self.assertEqual(_route_from_counts(5, 1, 6), "1-2")

    def test_port_classification_prefers_usb_and_skips_bluetooth(self):
        ports = [
            {"port": "COM4", "kind": "bluetooth", "description": "蓝牙链接上的标准串行", "hwid": "BTHENUM\\x"},
            {"port": "COM9", "kind": "usb-serial", "description": "USB-SERIAL CH340", "hwid": "USB VID_1A86&PID_7523"},
            {"port": "COM3", "kind": "serial", "description": "Standard Serial", "hwid": "ACPI\\PNP0501"},
        ]
        selected, skipped = _pick_candidates(ports)
        self.assertEqual([p["port"] for p in selected], ["COM9", "COM3"])
        self.assertEqual([p["port"] for p in skipped], ["COM4"])
        self.assertIn("蓝牙", skipped[0]["reason"])
        all_selected, all_skipped = _pick_candidates(ports, include_all=True)
        self.assertEqual([p["port"] for p in all_selected], ["COM4", "COM9", "COM3"])
        self.assertEqual(all_skipped, [])
        explicit, explicit_skipped = _pick_candidates(ports, explicit="socket://127.0.0.1:1")
        self.assertEqual(explicit[0]["port"], "socket://127.0.0.1:1")
        self.assertEqual(explicit_skipped, [])

    def test_serial_module_import_and_local_ports(self):
        self.assertIsNone(hardware.SERIAL_IMPORT_ERROR)
        ports = hardware.list_serial_ports()
        self.assertIsInstance(ports, list)
        for item in ports:
            self.assertIn(item["kind"], ("bluetooth", "usb-serial", "serial"))
            self.assertTrue(item["port"])


class DetectionTests(unittest.TestCase):
    def test_no_device_available_returns_honest_not_found(self):
        result = detect_hardware(port="socket://127.0.0.1:%d" % unused_port())
        self.assertFalse(result["found"])
        self.assertIsNone(result["device"])
        self.assertEqual(result["port"], None)
        self.assertIn("没有找到响应 ChipPilot", result["message"])
        self.assertTrue(result["errors"])

    def test_only_bluetooth_ports_are_not_probed_by_default(self):
        fake_ports = [{"port": "COM4", "kind": "bluetooth", "description": "蓝牙链接上的标准串行 (COM4)",
                       "hwid": "BTHENUM\\x", "name": "COM4", "vid": None, "pid": None}]
        with mock.patch("chippilot.hardware.list_serial_ports", return_value=fake_ports):
            result = detect_hardware()
        self.assertFalse(result["found"])
        self.assertEqual(result["candidates"], [])
        self.assertEqual(len(result["skipped"]), 1)
        self.assertIn("蓝牙", result["message"])

    def test_stlink_is_diagnosed_as_swd_not_serial(self):
        bt = [{"port": "COM4", "kind": "bluetooth", "description": "蓝牙链接上的标准串行 (COM4)",
               "hwid": "BTHENUM\\x", "name": "COM4", "vid": None, "pid": None}]
        reg = [{"vid": "0483", "pid": "3748", "instance": "7&x",
                "FriendlyName": "STM32 STLink", "DeviceDesc": "STMicroelectronics STLink dongle",
                "Service": "WinUSB"}]
        with mock.patch("chippilot.hardware.list_serial_ports", return_value=bt), \
             mock.patch("chippilot.hardware._registry_usb_devices", return_value=reg):
            result = detect_hardware()
            diag = hardware.diagnose_hardware()
        self.assertFalse(result["found"])
        self.assertIn("ST-Link", result["message"])
        self.assertIn("不是串口", result["message"])
        self.assertIn("USB-TTL", result["message"])
        self.assertEqual(result["probes"][0]["kind"], "stlink")
        self.assertEqual(result["probes"][0]["pid"], "3748")
        self.assertIs(result["probes"][0]["has_comport"], False)
        self.assertEqual(result["diagnosis"]["code"], "stlink-no-serial")
        self.assertTrue(any("PA9" in a and "PA10" in a for a in result["advice"]))
        self.assertEqual(diag["code"], "stlink-no-serial")
        self.assertEqual(diag["ports"], bt)
        self.assertIn("ST-Link", diag["title"])
        # A probe that exposes a matching virtual COM port is marked as having one.
        vcp = [{"port": "COM8", "kind": "usb-serial", "description": "STMicroelectronics Virtual COM Port",
                "hwid": "USB VID_0483&PID_374B", "name": "COM8", "vid": "0483", "pid": "374B"}]
        with mock.patch("chippilot.hardware.list_serial_ports", return_value=vcp), \
             mock.patch("chippilot.hardware._registry_usb_devices", return_value=[
                 {"vid": "0483", "pid": "374B", "instance": "7&y", "FriendlyName": "STM32 STLink v2-1",
                  "DeviceDesc": "STLink", "Service": "usbser"}]):
            probes = hardware.list_debug_probes(vcp)
        self.assertEqual(probes[0]["pid"], "374B")
        self.assertIs(probes[0]["has_comport"], True)

    def test_wrong_device_is_not_accepted(self):
        device = FakeChipPilotDevice(name="SomeOtherBoard", input_pin="PB1", route="2-3")
        with FakeDeviceServer(device) as srv:
            result = detect_hardware(port=srv.url)
        self.assertFalse(result["found"])
        self.assertIn("ChipPilot", " ".join([result["message"]] + [e["error"] for e in result["errors"]]))

    def test_detect_reads_identity_and_actual_jp1_scan(self):
        device = FakeChipPilotDevice(input_pin="PB1", route="2-3", uid="A1B2C3D4E5F6")
        with FakeDeviceServer(device) as srv:
            result = detect_hardware(port=srv.url)
            self.assertTrue(result["found"], result)
            self.assertEqual(result["device"]["name"], "ChipPilot-F103-R1")
            self.assertEqual(result["device"]["mcu"], "STM32F103C8T6")
            self.assertEqual(result["device"]["firmware"], "0.3")
            self.assertEqual(result["device"]["protocol"], 1)
            self.assertEqual(result["device"]["input"], "PB1")
            self.assertEqual(result["device"]["uid"], "A1B2C3D4E5F6")
            self.assertEqual(result["scan"]["route"], "2-3")
            self.assertEqual(result["scan"]["reportedRoute"], "2-3")
            self.assertTrue(result["scan"]["countsConsistent"])
            self.assertEqual((result["scan"]["pb1High"], result["scan"]["pa7High"], result["scan"]["rounds"]), (0, 6, 6))
            self.assertEqual(result["status"]["result"], "IDLE")
            self.assertEqual(result["measured"], None)
            self.assertTrue(result["simulated"])  # socket:// cannot prove physical presence
            self.assertIn("JP1 扫描为 2-3", result["message"])
            self.assertIn("CP:INFO", device.commands)
            self.assertIn("CP:SCAN", device.commands)
            # open + info again after scan proves it is a real interactive protocol exchange
            self.assertGreaterEqual(list(device.commands).count("CP:INFO"), 1)

    def test_scan_changes_when_physical_jumper_changes(self):
        device = FakeChipPilotDevice(input_pin="PA7", route="1-2")
        with FakeDeviceServer(device) as srv:
            result = detect_hardware(port=srv.url)
            self.assertEqual(result["device"]["input"], "PA7")
            self.assertEqual(result["scan"]["route"], "1-2")
            self.assertEqual((result["scan"]["pb1High"], result["scan"]["pa7High"]), (6, 0))

    def test_measure_old_firmware_with_2_3_gives_high_mismatch(self):
        device = FakeChipPilotDevice(input_pin="PB1", route="2-3", measure_delay=0.1)
        with FakeDeviceServer(device) as srv:
            result = measure_hardware(port=srv.url)
            self.assertTrue(result["found"], result)
            self.assertEqual(result["scan"]["route"], "2-3")
            self.assertEqual(result["device"]["input"], "PB1")
            self.assertEqual(result["measured"]["result"], "CP_HIGH_MISMATCH")
            self.assertEqual(result["measured"]["checks"], 2)
            self.assertEqual(result["status"]["result"], "CP_HIGH_MISMATCH")
            self.assertIn("回环实测 CP_HIGH_MISMATCH（2 次）", result["message"])

    def test_measure_new_firmware_with_2_3_passes_ten(self):
        device = FakeChipPilotDevice(input_pin="PA7", route="2-3", measure_delay=0.1)
        with FakeDeviceServer(device) as srv:
            result = measure_hardware(port=srv.url)
            self.assertEqual(result["measured"]["result"], "CP_PASS")
            self.assertEqual(result["measured"]["checks"], 10)
            self.assertEqual(result["scan"]["route"], "2-3")

    def test_measure_1_2_with_old_firmware_passes(self):
        device = FakeChipPilotDevice(input_pin="PB1", route="1-2", measure_delay=0.1)
        with FakeDeviceServer(device) as srv:
            result = measure_hardware(port=srv.url)
            self.assertEqual(result["scan"]["route"], "1-2")
            self.assertEqual(result["measured"]["result"], "CP_PASS")
            self.assertEqual(result["measured"]["checks"], 10)

    def test_open_both_and_uncertain_routes(self):
        for route, valid in [("open", True), ("both", False), ("uncertain", False)]:
            with self.subTest(route=route):
                device = FakeChipPilotDevice(input_pin="PA7", route=route, measure_delay=0.1)
                with FakeDeviceServer(device) as srv:
                    result = detect_hardware(port=srv.url)
                    self.assertTrue(result["found"], result)
                    self.assertEqual(result["scan"]["route"], route)
                    self.assertEqual(result["scan"]["valid"], valid)
                    self.assertEqual(result["scan"]["countsConsistent"], True)

    def test_scan_while_busy_returns_busy_then_idle_wait_succeeds(self):
        device = FakeChipPilotDevice(input_pin="PB1", route="2-3", measure_delay=0.4)
        device.state = "RUNNING"
        device.finish_at = time.monotonic() + 0.3
        device.pending_result = "CP_HIGH_MISMATCH"
        with FakeDeviceServer(device) as srv:
            result = detect_hardware(port=srv.url)
            self.assertTrue(result["found"], result)
            self.assertEqual(result["scan"]["route"], "2-3")

    def test_cli_json_with_fake_device(self):
        device = FakeChipPilotDevice(input_pin="PA7", route="2-3", measure_delay=0.1)
        with FakeDeviceServer(device) as srv:
            env = dict(os.environ)
            env["PYTHONIOENCODING"] = "utf-8"
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "chippilot.hardware", "--port", srv.url, "--measure", "--json"],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=20,
                env=env,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertTrue(data["found"])
            self.assertEqual(data["device"]["input"], "PA7")
            self.assertEqual(data["scan"]["route"], "2-3")
            self.assertEqual(data["measured"]["result"], "CP_PASS")
            self.assertEqual(data["measured"]["checks"], 10)


if __name__ == "__main__":
    unittest.main()
