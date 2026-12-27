import json
import base64
import io
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from chippilot import live
from chippilot import project_review as pr


IOC_BASIC = """#MicroXplorer Configuration settings - do not modify
File.Version=6
Mcu.Name=STM32F103C(8-B)Tx
Mcu.Package=LQFP48
Mcu.Pin0=PA13
Mcu.Pin1=PA14
Mcu.Pin2=PB0
Mcu.Pin3=PB1
Mcu.Pin4=PB6
Mcu.Pin5=PA9
Mcu.Pin6=PA0-WKUP
Mcu.Pin7=PA15
Mcu.Pin8=PA8
Mcu.Pin9=PB1
PA13.Signal=GPIO_Output
PA14.Signal=SYS_JTCK-SWCLK
PB0.Signal=GPIO_Output
PB0.GPIO_Label=LED
PB1.Signal=GPIO_Output
PB1.GPIO_Label=LED
PB6.Signal=I2C1_SCL
PA9.Signal=USART1_TX
PA8.Signal=USART1_TX
PA0-WKUP.Signal=GPIO_Input
PA0-WKUP.GPIO_Label=bad label
ProjectManager.ProjectName=ReviewFixture
ProjectManager.ToolChain=MDK-ARM
RCC.HSE_VALUE=8000000
"""

IOC_MAINH = """#MicroXplorer Configuration settings - do not modify
File.Version=6
Mcu.Name=STM32F103C(8-B)Tx
Mcu.Package=LQFP48
Mcu.Pin0=PB1
Mcu.Pin1=PA0-WKUP
Mcu.Pin2=PB3
Mcu.Pin3=PA13
Mcu.Pin4=PA14
PB1.Signal=GPIO_Input
PB1.GPIO_Label=CP_IN
PA0-WKUP.Signal=GPIO_Input
PA0-WKUP.GPIO_Label=KEY
PB3.Signal=GPIO_Output
PB3.GPIO_Label=SPARE
PA13.Signal=SYS_JTMS-SWDIO
PA14.Signal=SYS_JTCK-SWCLK
ProjectManager.ProjectName=MainHFixture
"""

MAIN_H = """#ifndef __MAIN_H
#define __MAIN_H
#define CP_IN_Pin GPIO_PIN_0
#define CP_IN_GPIO_Port GPIOB
#define SPARE_Pin GPIO_PIN_3
#define SPARE_GPIO_Port GPIOB
#endif
"""

MAIN_C = """int main(void) {
  /* USER CODE BEGIN 2 */
  /* USER CODE END 2 */
  while (1) {}
}
"""


def _line(outer, inner):
    return json.dumps(outer, ensure_ascii=False) + "||" + (json.dumps(inner, ensure_ascii=False) if inner is not None else '""') + "|"


def make_epro2(path, docs, title="NFC Demo"):
    """Build a tiny V3 .epro2 archive. docs: list of (docType, title, lines)."""
    lines = []
    ticket = 1
    for doc_type, doc_title, records in docs:
        uuid = "doc-%s-%d" % (doc_type.lower(), ticket)
        lines.append(_line({"type": "DOCHEAD", "ticket": ticket}, {"docType": doc_type, "uuid": uuid, "client": "test", "editVersion": "4.1.128"}))
        ticket += 1
        if doc_title:
            lines.append(_line({"type": "META", "ticket": ticket, "id": "meta"}, {"title": doc_title}))
            ticket += 1
        for outer, inner in records:
            outer = dict(outer)
            outer.setdefault("ticket", ticket)
            outer.setdefault("id", "id-%d" % ticket)
            ticket += 1
            lines.append(_line(outer, inner))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("project2.json", json.dumps({"title": title, "editorVersion": "4.1.128"}, ensure_ascii=False))
        zf.writestr("design.epru", "\n".join(lines) + "\n")


def pcb_records(components, pads, schematic=False):
    """components: [(id, designator, device)], pads: [(component_id, pad, net)]"""
    records = []
    for cid, des, device in components:
        records.append(({"type": "COMPONENT", "id": cid}, {"attrs": {}, "x": 1, "y": 1}))
        records.append(({"type": "ATTR", "id": cid + "-d"}, {"parentId": cid, "key": "Designator", "value": des}))
        records.append(({"type": "ATTR", "id": cid + "-v"}, {"parentId": cid, "key": "Device", "value": device}))
    for i, (cid, pad, net) in enumerate(pads):
        records.append(({"type": "PAD_NET", "id": ["PAD_NET", cid, str(pad), "n%d" % i]},
                        {"padNet": net, "padLen": 2 if net else 0}))
    return records


class CubeMXReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_ioc_flags_swd_conflict_duplicates_pairs_and_labels(self):
        path = self.root / "fixture.ioc"
        path.write_text(IOC_BASIC, encoding="utf-8")
        report = pr.review_project(str(path))
        self.assertEqual(report["kind"], "cubemx")
        self.assertEqual(report["stats"]["mcu"], "STM32F103C(8-B)Tx")
        self.assertEqual(report["stats"]["pins"], 10)
        codes = {i["code"] for i in report["issues"]}
        for expected in ("swd-conflict", "label-duplicate", "label-invalid", "i2c-pair", "uart-pair",
                         "pin-missing-signal", "pin-duplicate", "signal-duplicate", "no-generated-code"):
            self.assertIn(expected, codes)
        self.assertEqual(report["summary"]["errors"], 2)  # SWD conflict + duplicated USART1_TX
        self.assertTrue(any(i["severity"] == "error" for i in report["issues"]))
        self.assertIn("PA0", next(i for i in report["issues"] if i["code"] == "label-invalid")["detail"])
        self.assertIn("LED", next(i for i in report["issues"] if i["code"] == "label-duplicate")["detail"])

    def test_main_h_label_cross_check(self):
        path = self.root / "mainh.ioc"
        path.write_text(IOC_MAINH, encoding="utf-8")
        (self.root / "Core" / "Inc").mkdir(parents=True)
        (self.root / "Core" / "Src").mkdir(parents=True)
        (self.root / "Core" / "Inc" / "main.h").write_text(MAIN_H, encoding="utf-8")
        (self.root / "Core" / "Src" / "main.c").write_text(MAIN_C, encoding="utf-8")
        report = pr.review_project(str(self.root))
        codes = {i["code"] for i in report["issues"]}
        self.assertIn("mainh-mismatch", codes)
        self.assertIn("mainh-missing-label", codes)
        mismatch = next(i for i in report["issues"] if i["code"] == "mainh-mismatch")
        self.assertIn("CP_IN", mismatch["detail"])
        self.assertIn("PB1", mismatch["detail"])
        self.assertEqual(report["stats"]["pins"], 5)
        self.assertIn("Core/Inc/main.h", report["stats"]["generated_files"])
        self.assertNotIn("no-generated-code", codes)
        self.assertEqual(report["summary"]["errors"], 1)

    def test_dispatch_and_errors(self):
        with self.assertRaises(pr.ReviewError):
            pr.review_project("")
        with self.assertRaises(pr.ReviewError):
            pr.review_project(str(self.root / "missing.ioc"))
        bad = self.root / "notes.txt"
        bad.write_text("x", encoding="utf-8")
        with self.assertRaises(pr.ReviewError) as ctx:
            pr.review_project(str(bad))
        self.assertIn("暂不支持", str(ctx.exception))
        old = self.root / "old.epro"
        old.write_bytes(b"PK")
        with self.assertRaises(pr.ReviewError) as ctx:
            pr.review_project(str(old))
        self.assertIn("旧版 .epro", str(ctx.exception))
        (self.root / "x.ioc").write_text(IOC_MAINH, encoding="utf-8")
        report = pr.review_project(str(self.root))
        self.assertEqual(report["kind"], "cubemx")

    def test_software_checks_gpio_main_and_keil(self):
        ioc = """#MicroXplorer Configuration settings - do not modify
Mcu.Name=STM32F103C8Tx
Mcu.Pin0=PA13
Mcu.Pin1=PA14
Mcu.Pin2=PB0
Mcu.Pin3=PB1
Mcu.Pin4=PB2
PA13.Signal=SYS_JTMS-SWDIO
PA14.Signal=SYS_JTCK-SWCLK
PB0.Signal=GPIO_Output
PB0.GPIO_Label=LED
PB0.GPIO_PuPd=GPIO_NOPULL
PB1.Signal=GPIO_Input
PB1.GPIO_Label=BUTTON
PB1.GPIO_PuPd=GPIO_PULLUP
PB2.Signal=GPIO_Output
PB2.GPIO_Label=SPARE
PB2.GPIO_PuPd=GPIO_NOPULL
ProjectManager.ProjectName=SoftwareFixture
"""
        (self.root / "soft.ioc").write_text(ioc, encoding="utf-8")
        (self.root / "Core" / "Inc").mkdir(parents=True)
        (self.root / "Core" / "Src").mkdir(parents=True)
        (self.root / "MDK-ARM").mkdir(parents=True)
        (self.root / "Core" / "Inc" / "main.h").write_text(
            "#define LED_Pin GPIO_PIN_0\n#define LED_GPIO_Port GPIOB\n"
            "#define BUTTON_Pin GPIO_PIN_1\n#define BUTTON_GPIO_Port GPIOB\n"
            "#define SPARE_Pin GPIO_PIN_2\n#define SPARE_GPIO_Port GPIOB\n",
            encoding="utf-8",
        )
        (self.root / "Core" / "Src" / "main.c").write_text(
            '#include "main.h"\nint main(void){ HAL_Init(); while (1) {} }\n', encoding="utf-8"
        )
        (self.root / "Core" / "Src" / "gpio.c").write_text(
            "void MX_GPIO_Init(void) {\n"
            "GPIO_InitStruct.Pin = GPIO_PIN_0;\nGPIO_InitStruct.Mode = GPIO_MODE_INPUT;\n"
            "GPIO_InitStruct.Pull = GPIO_NOPULL;\nHAL_GPIO_Init(GPIOB, &GPIO_InitStruct);\n"
            "GPIO_InitStruct.Pin = GPIO_PIN_1;\nGPIO_InitStruct.Mode = GPIO_MODE_INPUT;\n"
            "GPIO_InitStruct.Pull = GPIO_PULLDOWN;\nHAL_GPIO_Init(GPIOB, &GPIO_InitStruct);\n}\n",
            encoding="utf-8",
        )
        (self.root / "MDK-ARM" / "Soft.uvprojx").write_text(
            "<Project><Targets><Target><TargetName>Soft</TargetName><Device>STM32F407VGTx</Device>"
            "<Groups><Group><Files>"
            "<File><FilePath>..\\Core\\Src\\main.c</FilePath></File>"
            "<File><FilePath>..\\Core\\Src\\missing.c</FilePath></File>"
            "</Files></Group></Groups></Target></Targets></Project>",
            encoding="utf-8",
        )
        report = pr.review_project(str(self.root / "soft.ioc"))
        codes = {i["code"] for i in report["issues"]}
        for expected in ("gpio-mode-mismatch", "gpio-pull-mismatch", "gpio-init-missing",
                         "main-init-missing", "keil-device-mismatch", "keil-source-missing"):
            self.assertIn(expected, codes)
        self.assertEqual(report["stats"]["source_files"], 3)
        self.assertGreater(report["stats"]["code_lines"], 5)
        self.assertEqual(report["stats"]["gpio_init_blocks"], 2)
        self.assertEqual(report["stats"]["gpio_expected"], 3)
        self.assertEqual(report["stats"]["keil_device"], "STM32F407VGTx")
        self.assertEqual(report["stats"]["keil_missing_sources"], 1)
        self.assertGreaterEqual(report["summary"]["errors"], 2)
        self.assertIn("PB2", next(i for i in report["issues"] if i["code"] == "gpio-init-missing")["evidence"])

    def test_uploaded_ioc_zip_and_epro2(self):
        report = pr.review_upload([
            {"path": "Board.ioc", "data": IOC_MAINH, "encoding": "utf-8"},
            {"path": "main.h", "data": MAIN_H, "encoding": "utf-8"},
        ], name="Uploaded Board.ioc")
        self.assertEqual(report["kind"], "cubemx")
        self.assertTrue(report["imported"])
        self.assertIn("导入", report["path"])
        self.assertIn("mainh-mismatch", {i["code"] for i in report["issues"]})
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("Demo/Board.ioc", IOC_MAINH)
            zf.writestr("Demo/Core/Inc/main.h", MAIN_H)
        report = pr.review_upload([{
            "path": "Demo.zip", "encoding": "base64",
            "data": base64.b64encode(buf.getvalue()).decode("ascii"),
        }], name="Demo.zip")
        self.assertEqual(report["kind"], "cubemx")
        self.assertIn("mainh-mismatch", {i["code"] for i in report["issues"]})
        ep = self.root / "up.epro2"
        make_epro2(ep, [("PCB", "Board", pcb_records([("c1", "R1", "x")], [("c1", 1, "GND")]))])
        report = pr.review_upload([{
            "path": "up.epro2", "encoding": "base64",
            "data": base64.b64encode(ep.read_bytes()).decode("ascii"),
        }], name="up.epro2")
        self.assertEqual(report["kind"], "lceda_epro2")
        with self.assertRaises(pr.ReviewError):
            pr.review_upload([{"path": "only.c", "data": "int main(){}", "encoding": "utf-8"}])


class Epro2ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_epro2_flags_missing_schematic_duplicate_empty_refs_and_no_nets(self):
        pcb = pcb_records(
            [("c1", "R1", "0805W8F1002T5E"), ("c2", "R1", "0805W8F1002T5E"),
             ("c3", "", "DRV8701ERGER"), ("c4", "C1", "CL10C220JB8NNNC")],
            [("c1", 1, ""), ("c1", 2, ""), ("c2", 1, ""), ("c2", 2, ""), ("c3", 1, ""), ("c4", 1, "")],
        )
        path = self.root / "demo.epro2"
        make_epro2(path, [("PCB", "DemoBoard", pcb)], title="NFC Demo")
        report = pr.review_project(str(path))
        self.assertEqual(report["kind"], "lceda_epro2")
        self.assertIn("NFC Demo", report["title"])
        self.assertIn("DemoBoard", report["title"])
        codes = {i["code"] for i in report["issues"]}
        for expected in ("epro2-missing-designators", "epro2-duplicate-designators",
                         "epro2-no-nets", "epro2-no-schematic", "epro2-direct-read-only"):
            self.assertIn(expected, codes)
        self.assertEqual(report["stats"]["components"], 4)
        self.assertEqual(report["stats"]["missing_designators"], 1)
        self.assertEqual(report["stats"]["duplicate_designator_groups"], 1)
        self.assertEqual(report["stats"]["named_nets"], 0)
        dup = next(i for i in report["issues"] if i["code"] == "epro2-duplicate-designators")
        self.assertIn("R1×2", dup["evidence"])
        missing = next(i for i in report["issues"] if i["code"] == "epro2-missing-designators")
        self.assertIn("c3", missing["evidence"])

    def test_epro2_with_schematic_and_named_nets_only_warns_single_pad_net(self):
        pcb = pcb_records(
            [("c1", "R1", "0805W8F1002T5E"), ("c2", "R2", "0805W8F1002T5E"), ("c3", "C1", "CL10C220JB8NNNC")],
            [("c1", 1, "GND"), ("c1", 2, "VCC"), ("c2", 1, "GND"), ("c2", 2, "SIG"), ("c3", 1, "VCC"), ("c3", 2, "NC")],
        )
        path = self.root / "good.epro2"
        make_epro2(path, [("SCH_PAGE", "P1", []), ("PCB", "MainBoard", pcb)], title="Good Demo")
        report = pr.review_project(str(path))
        codes = {i["code"] for i in report["issues"]}
        self.assertEqual(report["stats"]["components"], 3)
        self.assertEqual(report["stats"]["missing_designators"], 0)
        self.assertEqual(report["stats"]["duplicate_designator_groups"], 0)
        self.assertEqual(report["stats"]["named_nets"], 4)
        self.assertIn("epro2-single-pad-nets", codes)
        self.assertNotIn("epro2-no-nets", codes)
        self.assertNotIn("epro2-no-schematic", codes)
        self.assertNotIn("epro2-missing-designators", codes)
        single = next(i for i in report["issues"] if i["code"] == "epro2-single-pad-nets")
        self.assertIn("SIG", single["evidence"])
        self.assertIn("NC", single["evidence"])


class LcedaCliProcessingTests(unittest.TestCase):
    def test_bom_parsing_drc_flattening_and_issue_generation(self):
        bom = "No.\tQuantity\tDesignator\tValue\n1\t1\tR1\t10k\n2\t1\tR1\t1k\n3\t1\t\tNC\n"
        stats = pr._bom_stats(bom)
        self.assertEqual(stats["rows"], 3)
        self.assertEqual(stats["components"], 2)
        self.assertEqual(stats["duplicate_groups"], {"R1": 2})
        self.assertEqual(stats["empty"], 1)
        value = {
            "title": "Quick Demo",
            "boards": [{
                "board": "Board1", "bomText": bom,
                "netText": "PROTEL NETLIST 2.0\n[\nDESIGNATOR\nR1\n]\n(\nGND\n(\nVCC\n",
                "schDrc": [{"type": "warn", "rule": "ATTRMATCHCODE", "primitives": [{"name": "U1($1I1)"}]}],
                "pcbDrc": [{"name": "Netlist Error", "list": [{"name": "Netlist Error", "list": [{
                    "visible": True, "errorType": "Netlist Error", "ruleName": "Import Changes",
                    "explanation": {"str": "PCB and schematic netlist does not match."}}]}]}],
            }],
        }
        title, issues, stats = pr._lceda_issues_from_value(value, "quick.eprj2")
        self.assertEqual(title, "Quick Demo")
        codes = {i["code"] for i in issues}
        self.assertIn("lceda-bom-duplicate", codes)
        self.assertIn("lceda-bom-empty-ref", codes)
        self.assertIn("sch-drc", codes)
        self.assertIn("pcb-drc", codes)
        self.assertEqual(stats["bom_rows"], 3)
        self.assertEqual(stats["components"], 2)
        self.assertEqual(stats["named_nets"], 2)
        self.assertEqual(stats["sch_drc"], 1)
        self.assertEqual(stats["pcb_drc"], 1)
        self.assertTrue(any("netlist does not match" in i["detail"] for i in issues))


class ReviewLiveEndpointTests(unittest.TestCase):
    TOKEN = "review-test-token"

    def test_project_review_endpoint_token_and_result(self):
        server, state = live.create_server(0, token=self.TOKEN)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.03}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = "http://127.0.0.1:%d" % server.server_address[1]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ioc = Path(tmp.name) / "endpoint.ioc"
        ioc.write_text(IOC_MAINH, encoding="utf-8")

        def post(body, token=self.TOKEN):
            data = json.dumps(body).encode("utf-8")
            headers = {"Content-Type": "application/json"}
            if token is not None:
                headers["X-ChipPilot-Token"] = token
            req = urllib.request.Request(base + "/api/project/review", data=data, headers=headers, method="POST")
            return urllib.request.urlopen(req, timeout=20)

        result = json.loads(post({"path": str(ioc)}).read().decode("utf-8"))
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["kind"], "cubemx")
        self.assertIn("MainHFixture", result["result"]["title"])
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            post({"path": str(ioc)}, token=None)
        self.assertEqual(ctx.exception.code, 403)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            post({"path": str(Path(tmp.name) / "missing.ioc")})
        self.assertEqual(ctx.exception.code, 400)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            post({"path": ""})
        self.assertEqual(ctx.exception.code, 400)
        req = urllib.request.Request(
            base + "/api/project/review-import",
            data=json.dumps({"name": "Board.ioc", "files": [
                {"path": "Board.ioc", "data": IOC_MAINH, "encoding": "utf-8"},
                {"path": "main.h", "data": MAIN_H, "encoding": "utf-8"},
            ]}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-ChipPilot-Token": self.TOKEN},
            method="POST",
        )
        imported = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
        self.assertTrue(imported["ok"])
        self.assertEqual(imported["result"]["kind"], "cubemx")
        self.assertTrue(imported["result"]["imported"])
        self.assertIn("mainh-mismatch", {i["code"] for i in imported["result"]["issues"]})


if __name__ == "__main__":
    unittest.main()
