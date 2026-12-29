"""User-intent and physical core-board regressions. No remote API required."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from chippilot import compose, idea_tools, idea_delivery, system_board, system_firmware
from tests import test_idea as api_tests

REQUEST="我想要做一个stm32f103c8t6最小开发板"
ROOT=Path(__file__).resolve().parents[1]
CORE=json.loads((ROOT/"examples/idea/combo/core.json").read_text(encoding="utf8"))


class Intent(unittest.TestCase):
    def model(self,text,data):
        cfg=object()
        with patch.object(compose.route_ai,"json_request",return_value=json.dumps(data)) as ask:
            reply=compose.plan(text,cfg)
        ask.assert_called_once_with(cfg,compose.PROMPT,{"idea":text})
        return reply

    def test_exact_screenshot_both_sources(self):
        self.assertEqual(compose.plan(REQUEST),CORE)
        old={k:v for k,v in CORE.items() if k!="profile"}
        for response in (CORE,old,{"unsupported":True},{"profile":"core"},dict(old,mcu="C8304",uart=True)):
            with self.subTest(response=response):
                self.assertEqual(self.model(REQUEST,response),CORE)

    def test_no_user_peripheral_requirement(self):
        for t in ("做一块最小系统板","我想用 STM32 学习 GPIO，做个核心板","想做个学习板，不需要指示灯，不要串口"):
            d=compose.plan(t)
            self.assertFalse(d["uart"] or d["lights"])
            self.assertEqual(d["profile"],"core")
        self.assertEqual(self.model("想在调试器里练习跑程序",{"profile":"core"}),CORE)
        with self.assertRaises(ValueError):
            compose.validate({k:v for k,v in CORE.items() if k!="profile"})
        with self.assertRaises(ValueError):
            compose.plan("随便什么")

    def test_capacity_and_uart(self):
        d=self.model("128KB的学习板，串口看运行状态",CORE)
        self.assertEqual(d,dict(CORE,mcu="C8304",uart=True))
        self.assertIn("USART1_TX",idea_tools.ioc(d))
        self.assertIn("J3",system_board.circuit(d)["components"])
        self.assertIn("alive %lu",system_firmware.blocks(d)["3"])
        self.assertEqual(compose.plan("STM32F103CBT6 练习板")["mcu"],"C8304")

    def test_real_routes_to_gpio_headers(self):
        info=compose.describe(CORE)
        self.assertEqual(len(info["pins"]),10)
        self.assertIn("最小开发板",info["title"])
        c=system_board.circuit(CORE)["components"]
        for name in ("LED1","SW1","J3","J4","U2"):
            self.assertNotIn(name,c)
        for name in ("U1","R3","R4","C7","J1","J2","J5","J6"):
            self.assertIn(name,c)
        ioc=idea_tools.ioc(CORE)
        self.assertNotIn("I2C1_SDA",ioc)
        self.assertNotIn("USART1_TX",ioc)
        refs=system_board.rules(CORE)
        self.assertEqual(set(refs["positions"]),set(c))
        self.assertTrue(refs["referenceOnly"] and refs["strictSignals"])
        for ref,first in (("J5",14),("J6",25)):
            self.assertEqual(c[ref]["props"]["Supplier Part"],"C7501582")
            for i,port in enumerate(compose.BREAKOUT[ref]):
                self.assertIn(port+".GPIO_Label=EXT_"+port,ioc)
                self.assertIn(port+".GPIO_PuPd=GPIO_PULLUP",ioc)
                self.assertEqual(c[ref]["pinInfoMap"][str(i+1)],dict(net="EXT_"+port))
                self.assertEqual(c["U1"]["pinInfoMap"][str(first+i)],dict(net="EXT_"+port))
        code=system_firmware.blocks(CORE)
        self.assertIn("++cp_heartbeat",code["3"])
        self.assertIn("cp_inputs=",code["3"])
        self.assertNotIn("HAL_GPIO_WritePin",code["3"])
        self.assertNotIn("send_line",code["3"])

    def test_independent_choice_from_scenario(self):
        d=self.model("工位上想观察环境变化",dict(sensor=True,display=True))
        self.assertTrue(d["sensor"] and d["display"])
        self.assertFalse(d["key"] or d["uart"])
        self.assertEqual(compose.describe(d)["addresses"]["0x38"],"AHT20")
        d=self.model("我想记住完成了多少次操作",dict(memory=True))
        self.assertTrue(d["memory"] and d["key"] and d["uart"])
        d=self.model("按一下亮一会",dict(lights=[dict(when="timer")]))
        self.assertTrue(d["key"])
        self.assertEqual(d["lights"],[dict(when="timer",color="red",ms=5000)])
        d=self.model("太热时提醒我",dict(lights=[dict(when="temp",op="gt",value=30)]))
        self.assertTrue(d["sensor"])
        self.assertEqual(d["lights"][0]["color"],"red")

    def test_local_examples_without_components(self):
        d=compose.plan("想做个桌面温湿度计")
        self.assertTrue(d["sensor"] and d["display"])
        self.assertEqual(compose.plan("温度太高时提醒我")["lights"][0]["value"],30)
        self.assertEqual(compose.plan("按键亮一会")["lights"][0]["ms"],5000)

    def test_refuse_conflicts_and_unknown_features(self):
        for t in ("STM32F407 开发板","STM32F103C8T6 128KB核心板","带蓝牙的开发板",
                  "最小开发板带USB","F103开发板，要引出全部GPIO"):
            with self.subTest(text=t),self.assertRaises(ValueError):
                compose.plan(t)
        for bad in (dict(CORE,cmd="anything"),dict(CORE,uart="on"),dict(CORE,mcu="x"),{}):
            with self.assertRaises(ValueError):
                self.model(REQUEST,bad)
        with self.assertRaises(ValueError):
            self.model("我想测量温度",CORE)
        with self.assertRaises(ValueError):
            self.model("希望做个未知的海洋探测设备",{"unsupported":True})
        with self.assertRaises(ValueError):
            compose.validate(dict(CORE,lights=[dict(when="blink",color="red",ms=2000)]))


class IntentHTTP(unittest.TestCase):
    setUpClass=classmethod(api_tests.IdeaAPI.setUpClass.__func__)
    tearDownClass=classmethod(api_tests.IdeaAPI.tearDownClass.__func__)
    post=api_tests.IdeaAPI.post

    def test_planning_needs_only_idea(self):
        with patch.object(idea_delivery,"build") as build,patch.object(compose.route_ai,"json_request",return_value=json.dumps(CORE)):
            d=json.loads(self.post("plan",dict(source="api",text=REQUEST,revision=self.state.ai_config.revision)))
            self.assertTrue(d["ok"])
            self.assertEqual(d["result"]["plan"],CORE)
            self.assertIn("SWD",d["result"]["summary"])
            build.assert_not_called()


if __name__=="__main__":
    unittest.main()
