import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout

from chippilot.board import (HEADER, NETLIST, PINMAP, PROFILE, ROOT, compare,
                              load, read_board, snapshot)
from chippilot.engine import Firmware, analyze, report
from chippilot.report import html
from chippilot.reviewer import explain
from chippilot.__main__ import main


class Fixture(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.board = read_board()
        self.fw = Firmware.read()

    def write(self, data, name="candidate.json"):
        path = self.folder / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "chippilot", *map(str, args)],
                              cwd=ROOT, encoding="utf8", capture_output=True, timeout=15)


class WiringTests(Fixture):
    def test_actual_netlist(self):
        self.assertEqual(len(self.board.parts), 13)
        self.assertNotIn("U1", self.board.parts)
        self.assertEqual(self.board.parts["R3"]["value"], "1kΩ")
        self.assertEqual(self.board.signals, {"PROBE_OUT": "PB0", "PROBE_IN": "PB1",
                         "PROBE_ALT": "PA7", "I2C1_SCL": "PB6", "I2C1_SDA": "PB7"})
        self.assertEqual(self.board.routes, {"1-2": "PB1", "2-3": "PA7", "open": None})

    def test_not_a_pin_guess(self):
        data = load(PINMAP)
        data["pins"] = [x for x in data["pins"] if x["name"] != "PB0"]
        with self.assertRaisesRegex(ValueError, "不完整"):
            read_board(pinmap=self.write(data))

    def test_duplicate_pin(self):
        data = load(PINMAP)
        data["pins"].append(data["pins"][3])
        with self.assertRaisesRegex(ValueError, "重复占用"):
            read_board(pinmap=self.write(data))

    def test_wrong_physical_number(self):
        data = load(PINMAP)
        data["pins"][3]["pin"] = 1
        with self.assertRaisesRegex(ValueError, "封装脚号"):
            read_board(pinmap=self.write(data))

    def test_wrong_power(self):
        data = load(PINMAP)
        data["pins"][0]["header"] = "J1.2"
        with self.assertRaisesRegex(ValueError, "不一致"):
            read_board(pinmap=self.write(data))

    def test_external_mcu_only(self):
        data = load(PINMAP)
        data["part"] = "STM32G030C8T6"
        with self.assertRaisesRegex(ValueError, "仅支持"):
            read_board(pinmap=self.write(data))

    def test_reserved_debug_pin(self):
        data = load(PINMAP)
        data["pins"][2].update(pin=34, name="PA13")
        with self.assertRaisesRegex(ValueError, "保留脚"):
            read_board(pinmap=self.write(data))

    def test_busy_port(self):
        profile = load(PROFILE)
        profile["busy_gpio"] = ["PB0"]
        with self.assertRaisesRegex(ValueError, "占用"):
            read_board(profile=self.write(profile))

    def test_jumper_table_mismatch(self):
        data = load(PINMAP)
        data["jumper_settings"]["JP1"]["2-3"] = "PB0"
        with self.assertRaisesRegex(ValueError, "跳帽定义"):
            read_board(pinmap=self.write(data))

    def test_remap_with_matching_pin_number(self):
        data = load(PINMAP)
        data["pins"][2].update(pin=16, name="PA6")
        data["jumper_settings"]["JP1"]["2-3"] = "PA6"
        board = read_board(pinmap=self.write(data))
        proposal = analyze(board, "2-3", self.fw)
        self.assertEqual(proposal["state"], "REMAP")
        self.assertEqual(proposal["prediction"]["result"], "UNKNOWN")
        self.assertIn("+#define CP_IN_PIN GPIO_PIN_6", proposal["patch"])

    def test_wrong_pull_direction(self):
        data = load(PINMAP)
        data["pins"][2]["role"] = "output_push_pull_initial_low"
        with self.assertRaisesRegex(ValueError, "方向异常"):
            read_board(pinmap=self.write(data))

    def test_changed_resistor(self):
        netlist = load(NETLIST)
        netlist["components"]["gge10"]["props"]["Value"] = "0Ω"
        with self.assertRaisesRegex(ValueError, "R3"):
            read_board(netlist=self.write(netlist))

    def test_jumper_short(self):
        netlist = load(NETLIST)
        netlist["components"]["gge5"]["pinInfoMap"]["2"]["net"] = "3V3"
        with self.assertRaisesRegex(ValueError, "JP1"):
            read_board(netlist=self.write(netlist))

    def test_bad_oled_polarity(self):
        netlist = load(NETLIST)
        netlist["components"]["gge1"]["pinInfoMap"]["1"]["name"] = "VCC"
        with self.assertRaisesRegex(ValueError, "管脚"):
            read_board(netlist=self.write(netlist))

    def test_sensor_line_isolation(self):
        profile = load(PROFILE)
        profile["jp3"] = "open"
        board = read_board(profile=self.write(profile))
        self.assertEqual(board.sensor_lines_open, ["JP3"])
        self.assertEqual(analyze(board, "1-2", self.fw)["state"], "MATCH")

    def test_address_bounds_and_collision(self):
        for addr in ("0x3D", "0x78", "0x00", "0xGG", 56):
            with self.subTest(address=addr):
                cfg = load(PROFILE)
                cfg["sensor_7bit"] = addr
                with self.assertRaises(ValueError):
                    read_board(profile=self.write(cfg))

    def test_invalid_duplicate_json_key(self):
        path = self.folder / "conflict.json"
        path.write_text('{"a":1,"a":2}', encoding="utf8")
        with self.assertRaisesRegex(ValueError, "重复"):
            load(path)

    def test_diff_keeps_new_removed_and_changed(self):
        data = load(NETLIST)
        data["components"]["gge8"]["props"]["Designator"] = "R8"
        data["components"]["gge3"]["pinInfoMap"]["3"]["net"] = "NEW"
        new = self.write(data)
        changes = compare(snapshot(NETLIST, PINMAP), snapshot(new, PINMAP))
        kinds = {v["key"]: v["kind"] for v in changes}
        self.assertEqual([kinds[k] for k in ("R8", "R1", "J1.3")], ["新增", "删除", "变更"])
        with self.assertRaisesRegex(ValueError, "拓扑"):
            read_board(netlist=new)


class EngineTests(Fixture):
    def test_header_roundtrip(self):
        self.assertEqual(self.fw, Firmware.from_board(self.board, "1-2"))
        self.assertEqual(self.fw.render(), HEADER.read_text(encoding="ascii"))

    def test_foreign_header_not_processed(self):
        another = self.folder / "cp_map.h"
        another.write_text(self.fw.render() + "#define CUSTOM 1\n", encoding="ascii")
        with self.assertRaisesRegex(ValueError, "手写内容"):
            Firmware.read(another)

    def test_four_acceptance_outcomes(self):
        steps = report(self.board, self.fw, "2-3", demo=True)["steps"]
        self.assertEqual([(s["prediction"]["result"], s["prediction"]["checks"]) for s in steps],
                         [("CP_PASS", 10), ("CP_HIGH_MISMATCH", 2), ("CP_HIGH_MISMATCH", 2),
                          ("CP_PASS", 10)])
        self.assertEqual(steps[1]["prediction"]["samples"], [[0, 0], [1, 0]])
        self.assertEqual(steps[1]["patch"], "")

    def test_only_sampling_macros_changed(self):
        case = analyze(self.board, "2-3", self.fw)
        self.assertEqual([v for v in case["patch"].splitlines() if v.startswith("+#")],
                         ["+#define CP_IN_PORT GPIOA", "+#define CP_IN_PIN GPIO_PIN_7"])

    def test_invalid_jumper(self):
        with self.assertRaises(ValueError):
            analyze(self.board, "1-3", self.fw)

    def test_report_has_no_scripts(self):
        data = report(self.board, self.fw, "2-3", True)
        data["review"] = {"requested_model": "local", "comment": "<script>alert(0)</script>"}
        body = html(data)
        self.assertNotIn("<script>", body)
        self.assertIn("&lt;script&gt;", body)
        self.assertEqual(body.count('type="radio"'), 4)
        self.assertIn("default-src 'none'", body)

    def test_shipped_demo_is_current(self):
        data = report(self.board, self.fw, "2-3", True)
        self.assertEqual(data, load(ROOT / "examples/demo/report.json"))
        self.assertEqual(html(data), (ROOT / "examples/demo/report.html").read_text(encoding="utf8"))

    @patch("chippilot.reviewer.http.client.HTTPConnection")
    def test_model_optional_and_limited(self, mock):
        response = mock.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"choices":[{"message":{"content":"review only"}}]}'
        case = analyze(self.board, "2-3", self.fw)
        result = explain(case, "local-test", 8080)
        mock.assert_called_once_with("127.0.0.1", 8080, timeout=30)
        sent = mock.return_value.request.call_args.args[2]
        self.assertNotIn(b"cp_map.h", sent)
        self.assertNotIn(b"projectId", sent)
        self.assertEqual(result["comment"], "review only")
        mock.return_value.close.assert_called_once()

    @patch("chippilot.reviewer.http.client.HTTPConnection")
    def test_model_no_redirect(self, mock):
        mock.return_value.getresponse.return_value.status = 302
        with self.assertRaisesRegex(ValueError, "302"):
            explain(analyze(self.board, "1-2", self.fw), "local", 8000)
        mock.return_value.close.assert_called_once()

    @patch("chippilot.reviewer.http.client.HTTPConnection")
    def test_default_no_model(self, mock):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["demo"]), 0)
        mock.assert_not_called()


class CommandTests(Fixture):
    def test_export_recheck_and_refuse_overwrite(self):
        before = HEADER.read_bytes()
        out = self.folder / "new"
        cmd = ["export", "--jp1", "2-3", "--out", out]
        self.assertEqual(self.run_cli(*cmd).returncode, 2)
        self.assertFalse(out.exists())
        self.assertEqual(self.run_cli(*cmd, "--confirm").returncode, 0)
        self.assertEqual(Firmware.read(out / "cp_map.h").active, "PA7")
        self.assertEqual(self.run_cli("check", "--jp1", "2-3", "--firmware", out / "cp_map.h").returncode, 0)
        self.assertEqual(self.run_cli(*cmd, "--confirm").returncode, 2)
        self.assertEqual(HEADER.read_bytes(), before)

    def test_open_never_exports(self):
        out = self.folder / "open"
        ret = self.run_cli("export", "--jp1", "open", "--confirm", "--out", out)
        self.assertEqual(ret.returncode, 2)
        self.assertFalse(out.exists())

    def test_check_status_and_readonly(self):
        out = self.folder / "report"
        ret = self.run_cli("check", "--jp1", "2-3", "--out", out)
        self.assertEqual(ret.returncode, 1)
        self.assertTrue((out / "report.html").is_file())
        self.assertTrue((out / "cp_map.diff").is_file())
        self.assertFalse((out / "cp_map.h").exists())
        self.assertEqual(load(out / "report.json")["current"]["state"], "CHANGE")

    def test_malformed_input_stops_before_export(self):
        out = self.folder / "rejected"
        ret = self.run_cli("export", "--jp1", "1-2", "--pinmap", self.write({}),
                           "--out", out, "--confirm")
        self.assertEqual(ret.returncode, 2)
        self.assertNotIn("Traceback", ret.stderr)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
