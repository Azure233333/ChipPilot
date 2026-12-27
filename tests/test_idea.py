"""Offline interface, generation and saved EDA netlist regressions."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest import mock
import urllib.error
import urllib.request

from chippilot import ai, compose, design, eda_source, idea, idea_board, idea_delivery, idea_firmware, idea_keil, idea_tools, live

CASES = {"blink":"每0.5秒闪一次","toggle":"按键切换灯的亮灭","timer":"按按钮亮灯1分钟",
         "counter":"按键计数","monitor":"每3秒记录温湿度","temperature":"每3秒测温湿度，温度超过30度亮灯",
         "humidity":"湿度超过70%亮灯"}
DEMO=idea.ROOT/"examples/idea"
TEMP=idea.plan(CASES["temperature"])


class IdeaTests(unittest.TestCase):
    def test_seven_modes(self):
        self.assertEqual(set(CASES),set(idea.TITLES))
        for mode,text in CASES.items():
            d=idea.plan(text)
            self.assertEqual(d["mode"],mode)
            self.assertEqual(d["uart"],mode in idea.SENSORS or mode=="counter")
        self.assertEqual(idea.plan(CASES["blink"])["periodMs"],500)
        self.assertEqual(idea.plan(CASES["timer"])["periodMs"],60000)
        self.assertEqual(TEMP,dict(mode="temperature",threshold=30,periodMs=3000,uart=True))

    def test_unsupported_and_ambiguous(self):
        for text in ["", "做个智能家居","按键控制电机","蓝牙闪灯","高温报警","温度超过30.5度亮灯",
                     "温度超过30度同时湿度超过75%亮灯","湿度低于60%亮灯","每1秒测温湿度","每半秒闪一次"]:
            with self.subTest(text=text),self.assertRaises(ValueError):
                idea.plan(text)

    def test_untrusted_input(self):
        for d in [dict(TEMP,threshold=True),dict(TEMP,periodMs=False),dict(TEMP,mode=[]),
                  dict(TEMP,uart=False),dict(TEMP,threshold=81),dict(TEMP,path="x"),dict(TEMP,periodMs=1),
                  dict(TEMP,command="run"),{"mode":"unsupported"},dict(TEMP,threshold=3.5)]:
            with self.assertRaises(ValueError):
                idea.validate(d)
        with mock.patch("chippilot.route_ai.json_request") as req:
            with self.assertRaises(ValueError):
                idea.plan("api_key=private",object())
            req.assert_not_called()

    def test_provider_only_receives_idea(self):
        with mock.patch("chippilot.route_ai.json_request",return_value=json.dumps(TEMP)) as ask:
            self.assertEqual(idea.plan("描述内容",object()),TEMP)
            self.assertEqual(ask.call_args.args[2],{"idea":"描述内容"})
            for reply in ['{"mode":"blink","mode":"toggle"}',"{}",'[]',json.dumps(dict(TEMP,code="arbitrary"))]:
                ask.return_value=reply
                with self.assertRaises(ValueError):
                    idea.plan("描述内容",object())

    def test_ioc_and_circuit_consistency(self):
        for mode,text in CASES.items():
            d=idea.plan(text)
            raw=idea_tools.ioc(d)
            cfg=dict(row.split("=",1) for row in raw.splitlines() if "=" in row)
            self.assertNotIn("SPI2",raw)
            self.assertNotIn("No_Debug",raw)
            self.assertEqual(cfg["PA13.Mode"],"Serial_Wire")
            self.assertEqual(cfg["PA14.Mode"],"Serial_Wire")
            self.assertEqual(cfg["ProjectManager.ProjectName"],"ChipIdea")
            self.assertEqual(int(cfg["Mcu.PinsNb"]),len(idea.pins(d))+1)
            comp=idea_board.circuit(d)["components"]
            self.assertEqual("U2" in comp,mode in idea.SENSORS)
            self.assertEqual("SW1" in comp,mode in idea.BUTTONS)
            self.assertEqual("J3" in comp,d["uart"])
            idx=comp["U1"]["pinInfoMap"]
            for p in idea.pins(d):
                self.assertEqual(idx[str(p["number"])]["net"],p["net"])
                self.assertEqual(cfg[p["port"]+".Signal"],p["signal"])
            for number in ("1","9","24","36","48"):
                self.assertEqual(idx[number]["net"],"3V3")
            self.assertEqual(idx["44"]["net"],"BOOT0")
            self.assertEqual(idx["7"]["net"],"NRST")

    def test_real_library_and_nc_ids(self):
        lib={}
        idea_board.load_library(lib)
        self.assertEqual(set(lib["catalog"]),set(idea_board.CODES.values()))
        self.assertEqual(len(lib["catalog"]["C8734"]["locations"]),48)
        with TemporaryDirectory() as temp:
            root=Path(temp)
            src=root/"circuit.json"
            src.write_text(json.dumps(idea_board.circuit(TEMP)),encoding="utf8")
            project,connectivity=eda_source.generate(src,root/"test",idea=True)
            sheet=(project.parent/"sch/Circuit/P1.esch2").read_text(encoding="utf8")
            self.assertEqual(sheet.count('"key":"NO_CONNECT"'),sum(not v for row in connectivity.values() for v in row.values()))
            self.assertIn("C94868",sheet)

    def test_bom_from_real_editor(self):
        net=(DEMO/"temperature.net").read_text(encoding="utf-8-sig")
        data=idea_board.circuit(TEMP)
        groups=idea_delivery.collect(net,data)
        self.assertEqual(len(groups),9)
        self.assertEqual(sum(p["count"] for p in groups),19)
        with (DEMO/"LCSC.csv").open(encoding="utf-8-sig") as f:
            self.assertEqual({p["code"]:p["count"] for p in groups},{r["商品编号"]:int(r["数量"]) for r in csv.DictReader(f)})
        for changed in [net.replace("C8734","C99999"),net.replace("U1-46 ","U1-45 "),net.replace("LTST-C170KRKT","OTHER")]:
            with self.assertRaises(ValueError):
                idea_delivery.collect(changed,data)

    def test_application_boundaries(self):
        src="\n".join("/* USER CODE BEGIN "+n+" */\n/* USER CODE END "+n+" */" for n in ("Includes","0","2","3"))
        for m,text in CASES.items():
            result=idea_firmware.inject(src,idea.plan(text))
            self.assertEqual("valid_crc" in result,m in idea.SENSORS)
            self.assertEqual("pressed(now)" in result,m in idea.BUTTONS)
            self.assertNotIn("DECISION",result)
        self.assertIn("light(t > 300)",idea_firmware.inject(src,TEMP))
        with self.assertRaises(ValueError):
            idea_firmware.inject(src+src,TEMP)

    def test_gpio_mode(self):
        block="GPIO_InitStruct.Pin = LED_RUN_Pin; GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP; HAL_GPIO_Init(LED_RUN_GPIO_Port, &GPIO_InitStruct);"
        data=idea.plan("闪灯")
        idea_tools.check_gpio(block,"",data)
        with self.assertRaises(ValueError):
            idea_tools.check_gpio(block.replace("OUTPUT_PP","INPUT"),"",data)

    def test_missing_compiler_no_false_success(self):
        with mock.patch.object(idea_keil,"arm_exe",return_value=None):
            self.assertFalse(idea_tools.build_keil(None)["compiled"])


class IdeaAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server,cls.state=live.create_server(0,token="demo",ai_config=ai.AIConfig("compatible","test","http://127.0.0.1:1"))
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def post(self,action,body,token="demo"):
        req=urllib.request.Request(f"http://127.0.0.1:{self.server.server_port}/api/idea/"+action,
            data=json.dumps(body).encode(),headers={"Content-Type":"application/json","X-ChipPilot-Token":token})
        with urllib.request.urlopen(req,timeout=5) as res:
            return res.read()

    def test_token_and_no_arbitrary_files(self):
        for action in ("plan","build","download"):
            with self.assertRaises(urllib.error.HTTPError) as err:
                self.post(action,{},"wrong")
            self.assertEqual(err.exception.code,403)
        with self.assertRaises(urllib.error.HTTPError):
            self.post("download",{"id":"../../README.md"})

    def test_no_implicit_generation_or_provider_switch(self):
        with mock.patch.object(idea_delivery,"build") as build, mock.patch.object(idea.route_ai,"json_request") as ask:
            planned=json.loads(self.post("plan",{"source":"local","text":CASES["temperature"]}))
            self.assertEqual(planned["result"]["plan"],compose.plan(CASES["temperature"]))
            with self.assertRaises(urllib.error.HTTPError):
                self.post("plan",{"source":"api","text":"闪灯","revision":"stale"})
            build.assert_not_called()
            ask.assert_not_called()

    def test_download_and_tamper(self):
        with TemporaryDirectory() as td, mock.patch.object(idea_delivery,"build") as build:
            archive=Path(td)/"ChipIdea.zip"
            archive.write_bytes(b"abc")
            build.return_value={"directory":str(Path(td)/"Project"),"preview":False}
            data=json.loads(self.post("build",{"plan":compose.plan(CASES["temperature"])}))
            handle={"id":data["result"]["id"]}
            self.assertEqual(self.post("download",handle),b"abc")
            archive.write_bytes(b"wrong")
            with self.assertRaises(urllib.error.HTTPError):
                self.post("download",handle)
            self.assertFalse(design.LOCK.locked())
