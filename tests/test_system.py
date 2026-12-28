"""Offline checks for the v1.1 integrated design path. No live API credentials."""
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from chippilot import compose, idea_cli, idea_delivery, idea_tools, signoff, system_board, system_firmware

STATION = "用128KB主控，每3秒测温湿度，温度超过28度亮红灯，湿度超过70%亮绿灯，按键计数，掉电记忆，OLED屏，串口输出"
COUNTER = "按键计数，掉电记忆，计数达到10次亮红灯，每2秒闪绿灯，串口输出"


class Composition(unittest.TestCase):
    def test_shared_bus_and_packages(self):
        d=compose.plan(STATION)
        info=compose.describe(d)
        self.assertEqual(set(info["addresses"]),{"0x38","0x50","0x3C"})
        self.assertEqual(info["mcu"],"STM32F103CBT6")
        self.assertEqual(d["sampleMs"],3000)
        comp=system_board.circuit(d)["components"]
        self.assertEqual(len(comp),26)
        self.assertEqual(comp["U3"]["props"]["Supplier Part"],"C615210")
        self.assertEqual(comp["LED2"]["props"]["Supplier Part"],"C125090")
        self.assertEqual([x["net"] for x in comp["J4"]["pinInfoMap"].values()],
                         ["GND","3V3","I2C1_SCL","I2C1_SDA"])
        self.assertEqual(comp["U3"]["pinInfoMap"]["6"]["net"],"I2C1_SCL")
        ioc=idea_tools.ioc(d)
        self.assertIn("STM32F103CBTx",ioc)
        self.assertEqual(ioc.count("PB6.Signal=I2C1_SCL"),1)
        for pin in info["pins"]:
            self.assertIn(pin["port"]+".Signal="+pin["signal"],ioc)
            self.assertEqual(comp["U1"]["pinInfoMap"][str(pin["number"])]["net"],pin["net"])
        rules=system_board.rules(d)
        self.assertEqual(set(comp),set(rules["positions"]))
        self.assertTrue(rules["referenceOnly"] and rules["strictSignals"])
        self.assertEqual(rules["decoupling"]["C9"],"U3.8")

    def test_persistent_counter(self):
        d=compose.plan(COUNTER)
        self.assertIn("STM32F103C8Tx",idea_tools.ioc(d))
        self.assertNotIn("U2",system_board.circuit(d)["components"])
        code=system_firmware.blocks(d)
        self.assertIn("restore_count(&count)",code["2"])
        self.assertIn("save_count(count)",code["3"])
        self.assertIn("count >= 10U",code["3"])
        self.assertIn("2000U+on2",code["3"])
        self.assertIn("verified==n",code["0"])
        self.assertNotIn("start_sample",code["0"])

    def test_four_channel_ui_example(self):
        plan=compose.plan("每3秒测温湿度，温度超过30度或湿度超过75%亮红灯，温度不高于30度且湿度不高于75%亮绿灯，按键亮红灯5秒，故障亮绿灯，串口输出")
        self.assertEqual([t["when"] for t in plan["lights"]],["any","all","timer","fault"])
        self.assertEqual(plan["lights"][1]["tests"][0]["op"],"le")
        self.assertEqual(plan["lights"][2]["ms"],5000)
        self.assertIn("!waiting && !valid",system_firmware.blocks(plan)["3"])
        with self.assertRaises(ValueError):
            compose.plan("温度超过30度或湿度超过75%且计数达到4次亮红灯")

    def test_minimal_timer(self):
        d=compose.plan("按按钮亮绿灯1分钟")
        self.assertFalse(compose.i2c(d))
        self.assertFalse(d["uart"])
        self.assertIn("60000U",system_firmware.blocks(d)["3"])
        self.assertNotIn("I2C1",idea_tools.ioc(d))
        self.assertNotIn("J3",system_board.circuit(d)["components"])

    def test_independent_outputs(self):
        d=compose.plan("按住亮红灯，每0.5秒闪绿灯，计数达到4次亮红灯，按键翻转绿灯")
        self.assertEqual([x["when"] for x in d["lights"]],["held","blink","count","toggle"])
        self.assertEqual(len({x["port"] for x in compose.pins(d)}),7)
        self.assertEqual(d["lights"][1]["ms"],500)
        self.assertTrue(compose.plan("按键计数，每秒闪红灯")["uart"])
        self.assertTrue(compose.plan("每5秒测温湿度，每1秒闪绿灯")["uart"])

    def test_model_logic_compiles_to_bounded_predicates(self):
        d=compose.plan(STATION)
        d["lights"]=[dict(when=kind,color="red",tests=[
            dict(when="temp",op="lt",value=-3),dict(when="rh",op="ge",value=80),
            dict(when="count",op="gt",value=3)]) for kind in ("all","any")]
        cfg=object()
        with patch.object(compose.route_ai,"json_request",return_value=json.dumps(d)) as request:
            data=compose.plan("同时监测三项条件",cfg)
            request.assert_called_once_with(cfg,compose.PROMPT,{"idea":"同时监测三项条件"})
        code=system_firmware.blocks(data)["3"]
        for join in (" && "," || "):
            self.assertIn(join.join(["(valid && temp < -30)","(valid && rh >= 800)","(count > 3U)"]),code)

    def test_unsupported(self):
        for text in ["","按键计数，蓝牙上传","按键计数，电机控制","每-2秒闪灯",
                     "每"+"9"*480+"秒闪绿灯","每0.00001秒闪绿灯","每秒测温湿度",
                     "温度超过30.5度亮红灯","计数达到10次亮红灯湿度超过70%亮绿灯",
                     "温湿度，掉电记忆，OLED","每秒闪红灯，"*5]:
            with self.subTest(text=text[:24]),self.assertRaises(ValueError):
                compose.plan(text)

    def test_untrusted_reply(self):
        d=compose.plan(STATION)
        for incoming in [dict(d,cmd="tool"),dict(d,mcu="unknown"),dict(d,sampleMs=True),
                         dict(d,key=False),dict(d,sensor=False),dict(d,uart=1),
                         dict(d,lights=[dict(d["lights"][0],pin="PA13")]),
                         dict(d,lights=[dict(d["lights"][0],value=True)]),
                         dict(d,lights=[dict(when="any",tests=[],color="red")]),
                         dict(d,lights=[dict(when="blink",ms=2,color="green")])]:
            with self.assertRaises(ValueError):
                compose.validate(incoming)
        for bad in ['{"sensor":true,'+json.dumps(d)[1:],"[]","not JSON",'{"unsupported":true}']:
            with patch.object(compose.route_ai,"json_request",return_value=bad),self.assertRaises(ValueError):
                compose.plan("闪灯",object())

    def test_no_partial_success(self):
        report=dict(status="checked",pcbDRC=[],unrouted=0,netlistVerified=True,
                    geometryVerified=True,originalUnchanged=True)
        for key,val in [("pcbDRC",[{}]),("unrouted",1),("netlistVerified",False),
                        ("geometryVerified",False),("originalUnchanged",False),("status","failed")]:
            with self.assertRaises(ValueError):
                idea_delivery.verify_board(dict(report,**{key:val}),None,"")
        with TemporaryDirectory() as td:
            root=Path(td)
            (root/"pcb-check.json").write_text('{"drc":[],"unrouted":0,"pads":[]}')
            with patch.object(idea_delivery.design,"sch_map",return_value={("U1","1"):"3V3"}),self.assertRaises(ValueError):
                idea_delivery.verify_board(report,root,"")


class Snapshot(unittest.TestCase):
    folder=Path(__file__).resolve().parents[1]/"examples/idea/checked"

    def test_saved_station(self):
        checked=idea_cli.recheck(self.folder)
        self.assertEqual((checked["nets"],checked["pins"],checked["parts"]),(15,84,27))

    def test_changed_parts_or_copper(self):
        with TemporaryDirectory() as td:
            dest=Path(td)/"changed"
            shutil.copytree(self.folder,dest)
            bom=dest/"LCSC.csv"
            raw=bom.read_bytes()
            bom.write_bytes(raw.replace(b"C5248080,1",b"C5248080,2"))
            with self.assertRaisesRegex(ValueError,"LCSC.csv"):
                idea_cli.recheck(dest)
            bom.write_bytes(raw)
            pcb_file=dest/"pcb-check.json"
            pcb=idea_cli.load(pcb_file)
            pcb["tracks"].pop()
            pcb_file.write_text(json.dumps(pcb),encoding="utf8")
            with self.assertRaises(ValueError):
                idea_cli.recheck(dest)

    def test_plan_examples(self):
        for f in ("station","status","counter"):
            plan=idea_cli.load(self.folder.parent/"combo"/(f+".json"))
            self.assertTrue(compose.describe(plan)["selected"])


class ReturnPlane(unittest.TestCase):
    @staticmethod
    def check(x=100,net="SWCLK",radius=8,layer=12,slot=False,drills=()):
        outline=[(0,0),(140,0),(140,100),(0,100)]
        hole=[(x+a*radius,50+b*radius) for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))]
        rings=[outline,hole]
        if slot:
            rings.append([(56,52),(57,52),(57,72),(56,72)])
        pcb=dict(tracks=[["SWCLK",1,20,50,100,50,6]],drills=drills,
                 padGeometry=[dict(ref="J1",pin="3",x=x,y=50,layer=layer,net=net,
                                   shape=["ELLIPSE",14,14],rotation=0)])
        path={"rules":{"SWCLK":{"class":"clock"}}}
        return signoff.critical_corridors(path,pcb,[rings])["SWCLK"]

    def test_own_plated_endpoint(self):
        stats=self.check()
        self.assertEqual(stats["terminalOpenings"],1)
        self.assertEqual(stats["violations"],0)

    def test_wrong_pad_merged_opening_or_midspan(self):
        for kw in (dict(x=55),dict(net="SWDIO"),dict(layer=1),dict(radius=24)):
            with self.subTest(kw=kw):
                self.assertEqual(self.check(**kw)["violations"],1)

    def test_narrow_slot_or_drill_near_edge(self):
        self.assertEqual(self.check(slot=True)["violations"],1)
        self.assertEqual(self.check(drills=[["GND",45,55,6,12]])["violations"],1)


if __name__ == "__main__":
    unittest.main()
