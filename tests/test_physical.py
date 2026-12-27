"""Regression coverage for real package geometry, local bypass and plane returns."""
from pathlib import Path
import json
import tempfile
import unittest

from chippilot import copper, routing, route_rules, signoff


def pad(ref, pin, net, x, y=0):
    return dict(ref=ref, pin=str(pin), net=net, x=x, y=y, layer=1, shape=["RECT",24,24], rotation=0)


class PhysicalDesign(unittest.TestCase):
    def test_function_zones_crystal_and_cap(self):
        pads = [pad("U1",1,"3V3",-50),pad("U1",2,"GND",0),pad("U1",3,"OSC_IN",50),
                pad("U2",1,"VIN",-40),pad("U2",2,"3V3",40),pad("U2",3,"GND",0,60),
                pad("C1",1,"3V3",-40),pad("C1",2,"GND",40),
                pad("Y1",1,"OSC_IN",-30),pad("Y1",2,"GND",30)]
        cfg=route_rules.load_rules()
        cfg.update(positions={"U1":[800,700]},decoupling={"C1":"U1.1"})
        parts={p["ref"]:{"footprint":"test"} for p in pads}
        expected={(p["ref"],p["pin"]):p["net"] for p in pads}
        plan=routing.layout(parts,expected,cfg,pads)
        self.assertEqual(plan,routing.layout(parts,expected,cfg,pads))
        self.assertEqual(plan["positions"]["U1"],[800,700])
        self.assertIn("C1",plan["zones"]["主控"])
        self.assertIn("Y1",plan["zones"]["晶振与时钟"])
        self.assertIn("U2",plan["zones"]["电源输入与稳压"])
        for r in ("Y1","C1"):
            self.assertLess(sum(abs(a-b) for a,b in zip(plan["positions"][r],[800,700])),300)

    def test_local_decoupling(self):
        pads=[pad("U1",1,"3V3",100,120),pad("C1",1,"3V3",190,120),
              pad("C1",2,"GND",270,120),pad("U1",2,"GND",100,230),
              pad("U2",1,"3V3",450,290)]
        cfg=route_rules.load_rules()
        cfg.update(decoupling={"C1":"U1.1"})
        plan=routing.Router(pads,[550,400],cfg=cfg).run()
        link,=[p for p in plan["paths"] if p["role"]=="bypass"]
        self.assertEqual(link["powerPin"],"U1.1")
        self.assertEqual(link["vias"],0)
        self.assertEqual(plan["lines"][link["first"]][2:6],[100,120,190,120])
        cfg["decoupling"]["C1"]="U1.2"
        with self.assertRaisesRegex(ValueError,"去耦"):
            routing.Router(pads,[550,400],cfg=cfg)

    def test_drops_require_shared_readback_region(self):
        cfg=route_rules.load_rules()
        cfg.update(groundMode="drops")
        pads=[pad("U1",1,"GND",100,130),pad("U2",1,"GND",450,130)]
        data=routing.Router(pads,[600,300],cfg=cfg).run()
        self.assertEqual(data["audit"]["topology"],"pendingPlane")
        self.assertEqual(len(data["vias"]),2)
        with self.assertRaisesRegex(ValueError,"地过孔"):
            copper.audit(data,pads)
        def region(x,u):
            return [[x,-3,"L",u,-3,u,-27,x,-27,x,-3]]
        plane=dict(net="GND",layer=2,style="solid",regions=[region(3,57)])
        pcb=dict(planes=[plane],drills=data["vias"])
        contacts=signoff.plane_contacts(data,pcb)
        self.assertEqual(copper.audit(data,pads,plane_contacts=contacts)["topology"],"connected")
        plane["regions"]=[region(3,26),region(34,57)]
        with self.assertRaisesRegex(ValueError,"同一个"):
            signoff.plane_contacts(data,pcb)

    def test_clock_shadow_blocks_lower_layer_and_drill(self):
        for n in ("OSC_IN","OSC32_OUT","HSE_IN","XTAL2","SPI2_SCK","XOUT"):
            self.assertEqual(route_rules.classify(n),"clock")
        rt=routing.Router([pad("X1",1,"OSC_IN",80,120),pad("U1",1,"OSC_IN",360,120),
                           pad("R1",1,"A",80,220),pad("R2",1,"A",360,220)],[450,320])
        data=rt.run()
        self.assertEqual(data["audit"]["stats"]["OSC_IN"]["vias"],0)
        self.assertIn((20,12,2),rt.clock_shadow)
        self.assertIn((20,12),rt.clock_via)

    def test_elbows_do_not_count_t_joints(self):
        tracks=[["A",1,50,50,100,50,8],["A",1,100,50,100,100,8]]
        self.assertEqual(copper.corner_stats(tracks)["rightAngles"],1)
        tracks.append(["A",1,100,50,150,50,8])
        self.assertEqual(copper.corner_stats(tracks)["rightAngles"],0)
        self.assertEqual(copper.corner_stats(tracks)["junctions"],1)
        tracks[1][4:6]=[75,75]
        self.assertEqual(copper.corner_stats(tracks[:2])["acuteAngles"],1)

    def test_rule_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/"r.json"
            for rule in [dict(rotations={"C1":45}),dict(zones={"a":["U1"],"b":["U1"]}),
                         dict(groundMode="fill"),dict(passes=13),dict(decoupling={"C1":"U1"})]:
                file.write_text(json.dumps(rule),encoding="utf8")
                with self.assertRaises(ValueError):
                    route_rules.load_rules(file)
        cfg=route_rules.load_rules()
        cfg.update(nets={"3V3":{"root":"U1.1","trunkEnd":"U1.3"}})
        with self.assertRaisesRegex(ValueError,"主干终点"):
            routing.Router([pad("U1",1,"3V3",80,100),pad("U2",1,"3V3",360,100)],[450,230],cfg=cfg)


    def test_independent_trunk_and_branch_current_limits(self):
        cfg=route_rules.load_rules()
        cfg["currentBands"]=[[.25,14],[1.5,32]]
        cfg["nets"]={"3V3":{"currentA":1.2,"branchCurrentA":.2}}
        pads=[pad("U1",1,"3V3",100,100),pad("U2",1,"3V3",500,100),pad("U3",1,"3V3",300,250)]
        plan=routing.Router(pads,[600,400],cfg=cfg).run()
        self.assertEqual([(p["role"],p["width"]) for p in plan["paths"]],[("trunk",32),("branch",14)])
        del cfg["nets"]["3V3"]["branchCurrentA"]
        self.assertEqual(route_rules.resolve(cfg,["3V3"])["3V3"]["branch"],32)
        cfg["nets"]["3V3"]["branchCurrentA"]=1.8
        with self.assertRaises(ValueError):
            route_rules.resolve(cfg,["3V3"])
