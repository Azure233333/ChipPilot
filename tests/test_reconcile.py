import json
import base64
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from chippilot import live
from chippilot import project_review as pr
from chippilot import reconcile as rc


IOC = """#MicroXplorer Configuration settings - do not modify
File.Version=6
Mcu.Name=STM32F103C8Tx
Mcu.Package=LQFP48
Mcu.Pin0=PA13
Mcu.Pin1=PA14
Mcu.Pin2=PA0-WKUP
Mcu.Pin3=PA1
Mcu.Pin4=PA2
Mcu.Pin5=PB0
Mcu.Pin6=PB1
PA13.Signal=SYS_JTMS-SWDIO
PA14.Signal=SYS_JTCK-SWCLK
PA0-WKUP.Signal=GPIO_Input
PA0-WKUP.GPIO_Label=KEY
PA0-WKUP.GPIO_PuPd=GPIO_PULLUP
PA1.Signal=GPIO_Output
PA1.GPIO_Label=LED
PA1.GPIO_PuPd=GPIO_NOPULL
PA2.Signal=GPIO_Output
PA2.GPIO_Label=SPARE
PA2.GPIO_PuPd=GPIO_NOPULL
PB0.Signal=GPIO_Output
PB0.GPIO_Label=CP_OUT
PB0.GPIO_PuPd=GPIO_NOPULL
PB1.Signal=GPIO_Input
PB1.GPIO_Label=CP_IN
PB1.GPIO_PuPd=GPIO_PULLDOWN
ProjectManager.ProjectName=ReconBoard
ProjectManager.ToolChain=MDK-ARM
RCC.HSE_VALUE=8000000
"""

MAIN_H = """#define KEY_Pin GPIO_PIN_0
#define KEY_GPIO_Port GPIOA
#define LED_Pin GPIO_PIN_1
#define LED_GPIO_Port GPIOA
#define SPARE_Pin GPIO_PIN_2
#define SPARE_GPIO_Port GPIOA
#define CP_OUT_Pin GPIO_PIN_0
#define CP_OUT_GPIO_Port GPIOB
#define CP_IN_Pin GPIO_PIN_1
#define CP_IN_GPIO_Port GPIOB
"""

GPIO_C = """void MX_GPIO_Init(void) {
  GPIO_InitTypeDef GPIO_InitStruct = {0};
  GPIO_InitStruct.Pin = GPIO_PIN_0; GPIO_InitStruct.Mode = GPIO_MODE_INPUT; GPIO_InitStruct.Pull = GPIO_PULLUP; HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);
  GPIO_InitStruct.Pin = GPIO_PIN_1; GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP; GPIO_InitStruct.Pull = GPIO_NOPULL; HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);
  GPIO_InitStruct.Pin = GPIO_PIN_2; GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP; GPIO_InitStruct.Pull = GPIO_NOPULL; HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);
  GPIO_InitStruct.Pin = GPIO_PIN_0; GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP; GPIO_InitStruct.Pull = GPIO_NOPULL; HAL_GPIO_Init(GPIOB, &GPIO_InitStruct);
  GPIO_InitStruct.Pin = GPIO_PIN_1; GPIO_InitStruct.Mode = GPIO_MODE_INPUT; GPIO_InitStruct.Pull = GPIO_PULLDOWN; HAL_GPIO_Init(GPIOB, &GPIO_InitStruct);
}
"""

MAIN_C = """#include "main.h"
int main(void) {
  HAL_Init();
  SystemClock_Config();
  MX_GPIO_Init();
  /* USER CODE BEGIN 2 */
  /* USER CODE END 2 */
  while (1) {}
}
"""

DB_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Mcu RefName="STM32F103C8Tx" Package="LQFP48" xmlns="http://mcd.rou.st.com/modules.php?name=mcu">
  <Pin Name="VSS" Position="8" Type="Power"/>
  <Pin Name="VDD" Position="9" Type="Power"/>
  <Pin Name="PA0-WKUP" Position="10" Type="I/O"/>
  <Pin Name="PA1" Position="11" Type="I/O"/>
  <Pin Name="PA2" Position="12" Type="I/O"/>
  <Pin Name="PA7" Position="17" Type="I/O"/>
  <Pin Name="PB0" Position="18" Type="I/O"/>
  <Pin Name="PB1" Position="19" Type="I/O"/>
  <Pin Name="PA13" Position="34" Type="I/O"/>
  <Pin Name="PA14" Position="37" Type="I/O"/>
</Mcu>
"""


def make_netlist(comps, nets):
    lines = ["PROTEL NETLIST 2.0", ""]
    for dsg, part, fp in comps:
        lines += ["[", "DESIGNATOR", dsg, "FOOTPRINT", fp, "PARTTYPE", part, "Name", "", "*", "]", ""]
    for name, refs in nets:
        lines += ["(", name] + list(refs) + [")", ""]
    return "\n".join(lines)


def write_ioc_project(root):
    (root / "Core" / "Inc").mkdir(parents=True)
    (root / "Core" / "Src").mkdir(parents=True)
    (root / "Board.ioc").write_text(IOC, encoding="utf-8")
    (root / "Core" / "Inc" / "main.h").write_text(MAIN_H, encoding="utf-8")
    (root / "Core" / "Src" / "gpio.c").write_text(GPIO_C, encoding="utf-8")
    (root / "Core" / "Src" / "main.c").write_text(MAIN_C, encoding="utf-8")
    return root / "Board.ioc"


class NetlistParserTests(unittest.TestCase):
    def test_truncated_netlist_never_yields_partial_coverage(self):
        complete = make_netlist([("U1", "STM32F103C8T6", "LQFP48")], [("LED", ["U1-11"])])
        for bad in ("[\nDESIGNATOR\nU1\n", complete.rstrip()[:-1], "(\n\nU1-11\n)",
                    "(\nLED\nU1-11\n(\nKEY\nU1-10\n)", complete + "\n["):
            with self.subTest(text=bad), self.assertRaises(pr.ReviewError):
                rc.parse_protel_netlist(bad)

    def test_protel_parser_preserves_empty_values_and_star_marker(self):
        text = make_netlist(
            [("U1", "STM32F103C8T6", "LQFP48"), ("R1", "10k", "R0603")],
            [("GND", ["U1-8 R1-2 Passive", "R1-1 R1-1 Passive"]), ("KEY", ["U1-10 R1-2 Passive"])],
        )
        parsed = rc.parse_protel_netlist(text)
        self.assertEqual([c["designator"] for c in parsed["components"]], ["U1", "R1"])
        self.assertEqual(parsed["components"][0]["parttype"], "STM32F103C8T6")
        self.assertEqual({n["name"] for n in parsed["nets"]}, {"GND", "KEY"})
        self.assertEqual(parsed["pin_index"]["U1"]["10"], "KEY")
        self.assertEqual(parsed["pin_index"]["R1"]["1"], "GND")
        self.assertEqual(len(parsed["nets"][0]["pins"]), 2)
        self.assertIn("STM32F103C8T6", rc._netlist_mcu_candidates(parsed)[0]["parttype"])


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.db = self.root / "db" / "mcu"
        self.db.mkdir(parents=True)
        (self.db / "STM32F103C8Tx.xml").write_text(DB_XML, encoding="utf-8")
        self.old_env = os.environ.get("CHIPPILOT_CUBEMX_DB")
        os.environ["CHIPPILOT_CUBEMX_DB"] = str(self.db)
        self.addCleanup(self._restore_env)
        self.ioc = write_ioc_project(self.root)

    def _restore_env(self):
        if self.old_env is None:
            os.environ.pop("CHIPPILOT_CUBEMX_DB", None)
        else:
            os.environ["CHIPPILOT_CUBEMX_DB"] = self.old_env

    def test_grouped_cubemx_name_and_package_fallback(self):
        exact = self.db / "STM32F103C8Tx.xml"
        group = "STM32F103C(8-B)Tx"
        exact.rename(self.db / (group + ".xml"))
        (self.db / (group + ".xml")).write_text(DB_XML.replace("STM32F103C8Tx", group), encoding="utf-8")
        with mock.patch.object(rc, "_cubemx_db_candidates", return_value=[self.db]):
            for name in ("STM32F103C8Tx", "STM32F103C8T6", "STM32F103CBTx"):
                result = rc.find_cubemx_pinout(name)
                self.assertEqual(result["mcu"], group)
                self.assertEqual(result["pins"]["17"]["base"], "PA7")
            self.assertIsNone(rc.find_cubemx_pinout("STM32F103C6Tx"))
            self.assertIsNone(rc.find_cubemx_pinout("../STM32F103C8Tx"))
        with mock.patch.object(rc, "_cubemx_db_candidates", return_value=[]):
            self.assertEqual(rc.find_cubemx_pinout("STM32F103C8Tx")["pins"]["19"]["base"], "PB1")
            self.assertIsNone(rc.find_cubemx_pinout("STM32F103C8Ux"))

    def test_examples_compare_the_same_software_with_two_boards(self):
        demo = rc.example_reports()
        self.assertEqual(demo["original"]["summary"]["warnings"], 0)
        self.assertEqual(demo["original"]["stats"]["matched_pins"], 4)
        after = demo["rerouted"]
        self.assertEqual(after["stats"]["matched_pins"], 3)
        self.assertEqual(after["summary"]["warnings"], 2)
        rows = {r["pin"]: r for r in after["extra"]["pinTable"]}
        self.assertEqual(rows["PB1"]["gpio"], "ok")
        self.assertEqual(rows["PB1"]["status"], "net-unconnected")
        self.assertEqual(rows["PA7"]["status"], "net-unconfigured")
        self.assertNotIn(str(Path.cwd()), str(after))

    def test_explicit_designator_and_ambiguity(self):
        hw = make_netlist([("U1", "STM32F103C8T6", "LQFP48"), ("U2", "STM32F103C8T6", "LQFP48")],
                          [("KEY", ["U1-10"]), ("LED", ["U2-11"])])
        for ref, code in ((None, "cross-mcu-ambiguous"), ("U5", "cross-designator-not-found")):
            report = rc.reconcile(str(self.ioc), {"netlist": hw}, mcu_designator=ref)
            self.assertFalse(report["extra"]["cross"]["available"])
            self.assertIn(code, {i["code"] for i in report["issues"]})
            self.assertEqual(report["stats"]["matched_pins"], 0)
        result = rc.reconcile(str(self.ioc), {"netlist": hw}, mcu_designator="u2")
        self.assertEqual(result["stats"]["hardware_mcu_designator"], "U2")
        self.assertEqual(result["stats"]["matched_pins"], 1)

    def test_do_not_report_false_matches_for_unusable_mapping(self):
        cases = [
            ("STM32F407VGT6", "LQFP100", [("KEY", ["U1-10"])], "cross-mcu-mismatch"),
            ("STM32F103C8T6", "LQFP-64", [("KEY", ["U1-10"])], "cross-package-mismatch"),
            ("STM32F103C8T6", "LQFP48", [("KEY", ["U1-10"]), ("LED", ["U1-10"])], "cross-pin-conflict"),
            ("STM32F103C8T6", "LQFP48", [("GND", ["U1-8"])], "cross-no-mapped-io"),
        ]
        for part, fp, nets, code in cases:
            with self.subTest(code):
                hw = make_netlist([("U1", part, fp)], nets)
                result = rc.reconcile(str(self.ioc), {"netlist": hw})
                codes = {i["code"] for i in result["issues"]}
                self.assertIn(code, codes)
                self.assertFalse(result["extra"]["cross"]["available"])
                self.assertNotIn("cross-pin-ok", codes)
                self.assertNotIn("cross-pin-unconnected", codes)
                self.assertEqual(result["stats"]["matched_pins"], 0)

    def test_upload_and_local_netlist_decoding_agree(self):
        hw = make_netlist([("U1", "STM32F103C8T6", "LQFP48")], [("按键", ["u1-10"])])
        path = self.root / "board.net"
        for encoding in ("gb18030", "utf-16", "utf-8-sig"):
            raw = hw.encode(encoding)
            path.write_bytes(raw)
            item = {"path": path.name, "encoding": "base64", "data": base64.b64encode(raw).decode()}
            for source in (str(path), {"netlistFiles": [item]}):
                report = rc.reconcile(str(self.ioc), source)
                self.assertEqual(report["extra"]["pinTable"][0]["net"], "按键")

    def test_virtual_pins_and_similar_labels(self):
        self.ioc.write_text(IOC + "Mcu.Pin7=VP_SYS_VS_Systick\nVP_SYS_VS_Systick.Signal=SYS_VS_Systick\n",
                            encoding="utf-8")
        hw = make_netlist([("U1", "STM32F103C8T6", "LQFP48")], [("LED2", ["U1-11"])])
        report = rc.reconcile(str(self.ioc), {"netlist": hw})
        self.assertEqual(report["extra"]["cross"]["name_diffs"], 1)
        self.assertEqual(report["stats"]["expected_pins"], 5)
        self.assertFalse(rc._name_relation("TX1", "TX10"))
        self.assertFalse(rc._name_relation("按键1", "电源1"))
        self.assertTrue(rc._name_relation("电源_En", "电源-EN"))

    def test_select_ioc_unambiguously(self):
        (self.root / "Second.ioc").write_text(IOC, encoding="utf-8")
        with self.assertRaisesRegex(pr.ReviewError, "多个"):
            pr.review_project(self.root)
        with self.assertRaisesRegex(pr.ReviewError, "多个"):
            pr.review_upload([{"path": name, "data": IOC} for name in ["X.ioc", "Y.ioc"]])

    def test_main_c_gpio_macros_and_last_initialization(self):
        (self.root / "Core/Src/gpio.c").rename(self.root / "gpio-backup.txt")
        code = GPIO_C.replace("GPIO_PIN_0;", "CP_OUT_Pin;").replace("GPIOB,", "CP_OUT_GPIO_Port,")
        code = code.replace("GPIO_InitStruct", "cfg").replace("GPIO_PIN_1; cfg.Mode = GPIO_MODE_INPUT",
                                                           "CP_IN_Pin; cfg.Mode = GPIO_MODE_INPUT")
        code = code.replace("\n}", "\n  cfg.Mode = GPIO_MODE_OUTPUT_OD; HAL_GPIO_Init(CP_IN_GPIO_Port, &cfg);\n}")
        (self.root / "Core/Src/main.c").write_text(MAIN_C + code, encoding="utf-8")
        report = pr.review_cubemx(self.ioc)
        rows = {r["pin"]: r for r in report["extra"]["pinTable"]}
        self.assertEqual(rows["PB0"]["gpio"], "ok")
        self.assertEqual(rows["PB1"]["gpio"], "mode-mismatch")
        self.assertEqual(rows["PB1"]["initFile"], "main.c")
        self.assertIn("gpio-mode-mismatch", {i["code"] for i in report["issues"]})
        self.assertEqual(pr._parse_main_h("// #define OLD_Pin GPIO_PIN_3"), {})

    def test_reconcile_detects_hardware_only_and_firmware_only_pins(self):
        hw = make_netlist(
            [("U1", "STM32F103C8T6", "LQFP-48"), ("R1", "10k", "R0603")],
            [
                ("KEY", ["U1-10 R1-1 Passive", "R1-1 R1-1 Passive"]),
                ("LED", ["U1-11 R1-2 Passive"]),
                ("CP_OUT", ["U1-18 R1-2 Passive"]),
                ("CP_IN", ["U1-19 R1-2 Passive"]),
                ("FAN", ["U1-17 R1-2 Passive"]),
                ("GND", ["U1-8 R1-2 Passive"]),
                ("VCC", ["U1-9 R1-2 Passive"]),
            ],
        )
        report = rc.reconcile(software={"path": str(self.ioc)}, hardware={"netlist": hw})
        codes = {i["code"] for i in report["issues"]}
        self.assertEqual(report["kind"], "reconcile")
        self.assertIn("cross-pin-unconfigured", codes)
        self.assertIn("cross-pin-unconnected", codes)
        self.assertNotIn("cross-no-mcu", codes)
        self.assertEqual(report["stats"]["hardware_mcu_designator"], "U1")
        self.assertEqual(report["stats"]["hardware_mcu"], "STM32F103C8T6")
        self.assertEqual(report["stats"]["hardware_nets"], 7)
        self.assertEqual(report["stats"]["matched_pins"], 4)
        self.assertEqual(report["stats"]["expected_pins"], 5)
        self.assertEqual(report["stats"]["unconfigured_pins"], 1)
        self.assertEqual(report["stats"]["unconnected_pins"], 1)
        unc = next(i for i in report["issues"] if i["code"] == "cross-pin-unconfigured")
        self.assertIn("PA7", unc["evidence"])
        self.assertIn("FAN", unc["evidence"])
        uncon = next(i for i in report["issues"] if i["code"] == "cross-pin-unconnected")
        self.assertIn("PA2", uncon["evidence"])
        self.assertIn("SPARE", uncon["evidence"])
        rows = {r["pin"]: r for r in report["extra"]["pinTable"]}
        self.assertEqual(rows["PA0"]["status"], "matched")
        self.assertEqual(rows["PA7"]["status"], "net-unconfigured")
        self.assertEqual(rows["PA2"]["status"], "net-unconnected")
        self.assertEqual(rows["PA0"]["mainh"], "ok")
        self.assertEqual(rows["PA0"]["gpio"], "ok")
        self.assertIn("hardware_mcu", report["context"]["stats"])
        self.assertIn("unconfigured_pins", report["context"]["stats"])
        # Power pins must not be reported as unmapped MCU pins.
        self.assertNotIn("cross-unmapped-pins", codes)

    def test_reconcile_without_stm32_or_with_wrong_family(self):
        hw = make_netlist(
            [("U1", "NE555DR", "SOIC-8"), ("R1", "10k", "R0603")],
            [("OUT", ["U1-3 R1-1 Passive"]), ("GND", ["U1-1 R1-2 Passive"])],
        )
        report = rc.reconcile(software={"path": str(self.ioc)}, hardware={"netlist": hw})
        codes = {i["code"] for i in report["issues"]}
        self.assertIn("cross-no-mcu", codes)
        self.assertEqual(report["stats"]["hardware_nets"], 2)
        self.assertFalse(report["extra"]["cross"]["available"])
        self.assertNotIn("cross-pin-unconfigured", codes)
        self.assertNotIn("cross-pin-unconnected", codes)

        hw2 = make_netlist(
            [("U1", "STM32F407VGT6", "LQFP100"), ("R1", "10k", "R0603")],
            [("LED", ["U1-11 R1-2 Passive"])],
        )
        report2 = rc.reconcile(software={"path": str(self.ioc)}, hardware={"netlist": hw2})
        codes2 = {i["code"] for i in report2["issues"]}
        self.assertIn("cross-mcu-mismatch", codes2)
        self.assertEqual(report2["stats"]["hardware_mcu"], "STM32F407VGT6")

    def test_reconcile_with_uploaded_files_and_netlist_file(self):
        report = rc.reconcile(
            software={"name": "Board.ioc", "files": [
                {"path": "Board.ioc", "data": IOC, "encoding": "utf-8"},
                {"path": "Core/Inc/main.h", "data": MAIN_H, "encoding": "utf-8"},
                {"path": "Core/Src/main.c", "data": MAIN_C, "encoding": "utf-8"},
                {"path": "Core/Src/gpio.c", "data": GPIO_C, "encoding": "utf-8"},
            ]},
            hardware={"netlistFiles": [{"path": "board.net", "data": make_netlist(
                [("U1", "STM32F103C8T6", "LQFP48")],
                [("KEY", ["U1-10 X1-1 Passive"]), ("SPARE", ["U1-12 X1-2 Passive"])],
            ), "encoding": "utf-8"}]},
        )
        self.assertEqual(report["kind"], "reconcile")
        self.assertIn("导入", report["extra"]["software"]["path"])
        self.assertEqual(report["stats"]["matched_pins"], 2)
        self.assertIn("cross-pin-unconnected", {i["code"] for i in report["issues"]})


class ReconcileLiveEndpointTests(unittest.TestCase):
    TOKEN = "reconcile-test-token"

    def test_reconcile_endpoint(self):
        server, state = live.create_server(0, token=self.TOKEN)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.03}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = "http://127.0.0.1:%d" % server.server_address[1]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        db = root / "db" / "mcu"
        db.mkdir(parents=True)
        (db / "STM32F103C8Tx.xml").write_text(DB_XML, encoding="utf-8")
        old_env = os.environ.get("CHIPPILOT_CUBEMX_DB")
        os.environ["CHIPPILOT_CUBEMX_DB"] = str(db)
        def restore_env():
            if old_env is None:
                os.environ.pop("CHIPPILOT_CUBEMX_DB", None)
            else:
                os.environ["CHIPPILOT_CUBEMX_DB"] = old_env
        self.addCleanup(restore_env)
        ioc = write_ioc_project(root)
        hw = make_netlist(
            [("U1", "STM32F103C8T6", "LQFP48")],
            [("KEY", ["U1-10 X1-1 Passive"]), ("SPARE", ["U1-12 X1-2 Passive"])],
        )
        payload = {"software": {"path": str(ioc)}, "hardware": {"netlist": hw}, "mcuDesignator": "U1"}
        req = urllib.request.Request(
            base + "/api/project/reconcile", data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-ChipPilot-Token": self.TOKEN}, method="POST",
        )
        result = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["kind"], "reconcile")
        self.assertIn("cross-pin-unconnected", {i["code"] for i in result["result"]["issues"]})
        payload["mcuDesignator"] = "U99"
        req.data = json.dumps(payload).encode("utf-8")
        with urllib.request.urlopen(req, timeout=10) as response:
            rejected = json.load(response)["result"]
        self.assertIn("cross-designator-not-found", {i["code"] for i in rejected["issues"]})
        self.assertFalse(rejected["extra"]["cross"]["available"])
        bad = urllib.request.Request(
            base + "/api/project/reconcile", data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(bad, timeout=20)
        self.assertEqual(ctx.exception.code, 403)


if __name__ == "__main__":
    unittest.main()
