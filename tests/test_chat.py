import json
import re
import tempfile
import unittest
from pathlib import Path

from chippilot.board import HEADER, read_board
from chippilot.chat import CHAT_DIR, ROOT, build_data, build_html, write_demo
from chippilot.engine import Firmware, analyze, report


class ChatBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build_data()
        cls.board = read_board()
        cls.old = Firmware.read()
        cls.new = Firmware.from_board(cls.board, "2-3")

    def test_meta_and_schema(self):
        m = self.data["meta"]
        self.assertEqual(self.data["schema"], "chippilot.chat/1")
        self.assertEqual(m["version"], "v1.0")
        self.assertEqual(m["edition"], "副本设计 + 工程对账版")
        self.assertEqual(m["part"] if "part" in m else self.data["board"]["part"], "STM32F103C8T6")
        self.assertIn("离线推演", m["status"])
        self.assertIn("未做 PCB", m["notice"])

    def test_all_six_analyses_match_the_engine(self):
        expected = {
            "1-2|old": ("MATCH", "CP_PASS", 10),
            "1-2|new": ("CHANGE", "CP_HIGH_MISMATCH", 2),
            "2-3|old": ("CHANGE", "CP_HIGH_MISMATCH", 2),
            "2-3|new": ("MATCH", "CP_PASS", 10),
            "open|old": ("OPEN", "CP_HIGH_MISMATCH", 2),
            "open|new": ("OPEN", "CP_HIGH_MISMATCH", 2),
        }
        self.assertEqual(set(self.data["analysis"]), set(expected))
        for key, (state, result, checks) in expected.items():
            pos, fw_id = key.split("|")
            fw = self.old if fw_id == "old" else self.new
            engine_case = analyze(self.board, pos, fw)
            case = self.data["analysis"][key]
            for field in ("state", "position", "output", "connected", "reads", "advice", "patch", "prediction"):
                self.assertEqual(case[field], engine_case[field], f"{key}.{field}")
            self.assertEqual(case["key"], key)
            self.assertEqual(case["firmware"], fw_id)
            self.assertEqual((case["state"], case["prediction"]["result"], case["prediction"]["checks"]),
                             (state, result, checks), key)

    def test_exports_only_exist_for_change_states(self):
        change_keys = {k for k, v in self.data["analysis"].items() if v["state"] == "CHANGE" and v["patch"]}
        self.assertEqual(set(self.data["exports"]), change_keys)
        self.assertEqual(set(change_keys), {"2-3|old", "1-2|new"})
        for key, bundle in self.data["exports"].items():
            pos, fw_id = key.split("|")
            fw = self.old if fw_id == "old" else self.new
            expected_header = Firmware.from_board(self.board, pos).render()
            case = analyze(self.board, pos, fw)
            self.assertEqual([f["name"] for f in bundle["files"]], ["cp_map.h", "cp_map.diff", "review.json"])
            self.assertEqual(bundle["files"][0]["content"], expected_header)
            self.assertEqual(bundle["files"][1]["content"], case["patch"])
            review = json.loads(bundle["files"][2]["content"])
            self.assertEqual(review, report(self.board, fw, pos))
            self.assertEqual(review["current"]["state"], "CHANGE")
            self.assertEqual(review["current"]["prediction"], case["prediction"])

    def test_generated_headers_round_trip_through_firmware_reader(self):
        with tempfile.TemporaryDirectory() as folder:
            for key, bundle in self.data["exports"].items():
                pos = key.split("|")[0]
                path = Path(folder) / (key.replace("|", "_") + ".h")
                path.write_text(bundle["files"][0]["content"], encoding="ascii")
                fw = Firmware.read(path)
                self.assertEqual(fw.active, self.board.route(pos), key)
                self.assertEqual(fw.wiring(), ("PB0", "PB1", "PA7"), key)
                self.assertEqual(fw.render(), bundle["files"][0]["content"], key)

    def test_demo_steps_are_exactly_the_v01_demo(self):
        engine_demo = report(self.board, self.old, "2-3", demo=True)
        steps = self.data["demo"]["steps"]
        self.assertEqual(len(steps), 4)
        self.assertEqual([s["title"] for s in steps], ["正常回环", "拔下跳帽", "改脚，旧固件", "改脚，新固件"])
        for i, (got, want) in enumerate(zip(steps, engine_demo["steps"])):
            self.assertEqual(got["index"], i)
            for field in ("title", "state", "position", "output", "connected", "reads", "advice", "patch", "prediction"):
                self.assertEqual(got[field], want[field], f"step {i}.{field}")

    def test_board_pinout_views(self):
        headers = [p["header"] for p in self.data["board"]["headerPins"]]
        self.assertEqual(headers, ["J1.1", "J1.2", "J1.3", "J1.4", "J2.1", "J2.2", "J2.3"])
        self.assertEqual(self.data["board"]["headerPins"][-1]["net"], "PROBE_ALT")
        self.assertEqual(self.data["board"]["headerPins"][-1]["name"], "PA7")
        self.assertEqual(self.data["board"]["reserved"],
                         ["PA13", "PA14", "PA15", "PB3", "PB4", "PB2", "PA11", "PA12"])
        i2c = self.data["board"]["i2c"]
        self.assertEqual((i2c["scl"], i2c["sda"], i2c["jp2"], i2c["jp3"]), ("PB6", "PB7", "1-2", "1-2"))
        self.assertEqual(i2c["oled"]["candidates"], ["0x3C", "0x3D"])
        self.assertEqual(i2c["sensor"]["address"], "0x38")

    def test_multi_mcu_reference_data(self):
        mcu = self.data["mcu"]
        families = mcu["families"]
        self.assertGreaterEqual(len(families), 13)
        ids = [f["id"] for f in families]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(sum(1 for f in families if f.get("r1")), 1)
        current = next(f for f in families if f["id"] == "stm32f103")
        self.assertTrue(current["r1"])
        self.assertIn("STM32F103C8T6", current["name"])
        self.assertTrue({"esp32", "esp32c3", "rp2040", "atmega328p", "stc89c52",
                         "nrf52840", "gd32f303", "ch32v203", "pic16f877a"}.issubset(set(ids)))
        for family in families:
            for key in ("id", "short", "name", "vendor", "family", "core", "voltage",
                        "clock", "debug", "toolchain", "highlights", "watch", "ask"):
                self.assertTrue(family.get(key), (family.get("id"), key))
            self.assertTrue(family["ask"].endswith(("？", "?")), family["id"])
        self.assertIn("STM32F103C8T6", mcu["note"])
        self.assertIn("AI", mcu["note"])


class ShippedChatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build_data()
        cls.html = build_html(cls.data)
        cls.json = json.dumps(cls.data, ensure_ascii=False, indent=2) + "\n"

    def test_shipped_files_are_current(self):
        self.assertEqual((CHAT_DIR / "chat-data.json").read_text(encoding="utf-8"), self.json)
        self.assertEqual((CHAT_DIR / "index.html").read_text(encoding="utf-8"), self.html)

    def test_html_is_self_contained_and_offline(self):
        self.assertIn("Content-Security-Policy", self.html)
        self.assertIn("default-src 'none'", self.html)
        self.assertIn("connect-src 'self'", self.html)
        self.assertIn("__CHIP_LIVE__", self.html)  # runtime detection hook
        self.assertIn("hw-detect", self.html)
        self.assertIn("ai-toggle", self.html)
        self.assertIn("mcu-toggle", self.html)
        self.assertIn("mcu-dialog", self.html)
        self.assertIn("/api/ai/chat/stream", self.html)
        self.assertIn("data-ai-stop", self.html)
        self.assertIn("ai-thinking", self.html)
        self.assertIn("/api/ai/chat", self.html)
        self.assertIn("AI 解释", self.html)
        # Example URLs in help/placeholders are text only; no external resource may be loaded or called.
        self.assertNotIn('fetch("https://', self.html)
        self.assertNotIn("fetch('https://", self.html)
        self.assertNotIn("@@CHAT_", self.html)
        self.assertNotIn("__CHAT_VERSION__", self.html)
        self.assertNotRegex(self.html, r"<script[^>]+\bsrc\s*=")
        self.assertNotRegex(self.html, r"<link[^>]+\bhref\s*=\s*[\"']https?://")
        self.assertNotRegex(self.html, r"url\(\s*[\"']?https?://")
        self.assertNotIn("@import", self.html)
        self.assertEqual(self.html.count("</script>"), 3)
        self.assertIn("ChipPilotChatCore", self.html)
        self.assertIn("cp-data", self.html)
        self.assertIn("v1.0", self.html)
        self.assertLess(len(self.html.encode("utf-8")), 400_000)

    def test_embedded_data_cannot_break_out_of_the_json_script(self):
        # No literal "</script" may appear before the three intentional closing tags.
        body = self.html.split('<script type="application/json" id="cp-data">', 1)[1]
        data_text = body.split("</script>", 1)[0]
        self.assertNotIn("</script", data_text.lower())
        embedded = json.loads(data_text.replace("<\\/", "</"))
        self.assertEqual(embedded, self.data)

    def test_ui_script_ids_exist_in_markup(self):
        ui = (ROOT / "chippilot" / "chat_ui.js").read_text(encoding="utf-8")
        ids = set(re.findall(r'getElementById\("([^"]+)"\)', ui))
        for element_id in ids:
            self.assertIn(f'id="{element_id}"', self.html, element_id)
        for selector in re.findall(r'querySelector(?:All)?\("([^"]+)"\)', ui):
            if "[" not in selector and "." not in selector and "#" not in selector:
                self.assertIn(f'id="{selector}"', self.html, selector)

    def test_write_demo_and_check(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "chat"
            files = write_demo(out)
            self.assertEqual({p.name for p in files}, {"index.html", "chat-data.json"})
            self.assertEqual((out / "index.html").read_text(encoding="utf-8"), self.html)
            self.assertEqual((out / "chat-data.json").read_text(encoding="utf-8"), self.json)
            write_demo(out, check=True)
            (out / "index.html").write_text("stale", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "已过期"):
                write_demo(out, check=True)

    def test_csp_and_unsafe_apis_are_not_used(self):
        ui = (ROOT / "chippilot" / "chat_ui.js").read_text(encoding="utf-8")
        self.assertNotIn("eval(", ui)
        self.assertNotIn("new Function", ui)
        self.assertNotIn("localStorage", ui)
        self.assertNotIn("document.write", ui)
        self.assertIn("textContent = text", ui)  # user text is inserted as text, not HTML
        self.assertIn("esc(", ui)  # dynamic data in templates is escaped


if __name__ == "__main__":
    unittest.main()
