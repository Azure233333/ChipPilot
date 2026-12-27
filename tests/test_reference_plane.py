"""Checks for top-side escape and saved ground-plane geometry."""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from chippilot import copper, route_rules, routing, signoff


def config(**opts):
    with tempfile.TemporaryDirectory() as td:
        f=Path(td)/"r.json"
        f.write_text(json.dumps(opts),encoding="utf8")
        return route_rules.load_rules(f)


def pad(ref,n,x,y,layer=1):
    return dict(net=n,ref=ref,pin="1",x=x,y=y,rotation=0,layer=layer,shape=["RECT",22,22])


def board():
    return [pad("J1","A",80,100,12),pad("J2","A",420,100,12),
            pad("U1","GND",80,260),pad("U2","GND",420,260)]


class TopSide(unittest.TestCase):
    def test_top_trunk_and_ground_only_vias(self):
        cfg=config(referenceOnly=True,groundMode="drops",nets={
            "A":{"through":[[170,190],[330,190]],"root":"J1.1","trunkEnd":"J2.1"}})
        p=routing.Router(board(),[500,360],cfg=cfg).run()
        self.assertTrue(p["referenceOnly"])
        self.assertEqual({l[1] for l in p["lines"]},{1})
        self.assertEqual([v[0] for v in p["vias"]],["GND","GND"])
        self.assertIn(["A",1,170,190,330,190,7],p["lines"])
        self.assertEqual(p["quality"]["topSignalPercent"],100)
        self.assertFalse(p["audit"]["corners"]["issues"])
        broken=deepcopy(p)
        broken["lines"][0][1]=2
        with self.assertRaisesRegex(ValueError,"底层留给参考地"):
            copper.audit(broken,board(),planning=True)
        p["vias"][0][0]="A"
        with self.assertRaisesRegex(ValueError,"非地过孔"):
            copper.audit(p,board(),planning=True)

    def test_no_implicit_fallback(self):
        with self.assertRaisesRegex(ValueError,"参考地铜"):
            routing.Router(board()[:2],[500,360],cfg=config(referenceOnly=True))
        pins=board()
        pins[0]["layer"]=2
        with self.assertRaisesRegex(ValueError,"底层焊盘"):
            routing.Router(pins,[500,360],cfg=config(referenceOnly=True))

    def test_invalid_guides(self):
        for bad in ([],[[10,3.5]],[[300]],[[0,300]],[[50,75]]*13):
            cfg=config(nets={"A":{"root":"J1.1","trunkEnd":"J2.1","through":bad}})
            with self.assertRaisesRegex(ValueError,"引导点"):
                route_rules.resolve(cfg,["A"])
        with self.assertRaisesRegex(ValueError,"referenceOnly"):
            config(referenceOnly=1)
        cfg=config(nets={"A":{"through":[[100,200]]}})
        with self.assertRaisesRegex(ValueError,"引导点"):
            route_rules.resolve(cfg,["A"])
        cfg=config(nets={"A":{"root":"J1.1","trunkEnd":"J2.1","through":[[123,110]]}})
        with self.assertRaisesRegex(ValueError,"网格"):
            routing.Router(board(),[500,360],cfg=cfg).run()

    def test_power_trunk_before_signal_and_taps_after(self):
        pins=board()+[pad("U3","VCC",80,180),pad("U4","VCC",420,180),
                      pad("U5","VCC",250,230)]
        cfg=config(referenceOnly=True,groundMode="drops")
        p=routing.Router(pins,[500,360],cfg=cfg).run()
        steps=[(r["net"],r["role"]) for r in p["paths"]]
        self.assertLess(steps.index(("VCC","trunk")),steps.index(("A","trunk")))
        self.assertGreater(steps.index(("VCC","branch")),steps.index(("A","trunk")))


class ReturnPath(unittest.TestCase):
    def setUp(self):
        self.p=dict(reference="GND",referenceOnly=True,rules={"SCK":{"class":"clock"}},bounds=[400,200])
        self.rings=[[3,-3,"L",37,-3,37,-17,3,-17,3,-3]]
        self.pcb=dict(planes=[dict(net="GND",layer=2,style="solid",regions=[self.rings])],
                      tracks=[["SCK",1,60,100,340,100,8]],drills=[])

    def check(self):
        r=signoff.reference_check(self.p,self.pcb,[])
        signoff.enforce_reference(self.p,self.pcb,r)
        return r

    def test_solid_with_no_cuts(self):
        r=self.check()
        self.assertEqual(r["status"],"screened")
        self.assertEqual(r["criticalCorridors"]["SCK"]["violations"],0)
        self.assertGreater(r["criticalCorridors"]["SCK"]["minimumMarginMil"],20)

    def test_narrow_slot_between_samples(self):
        self.rings.append([16,-9,"L",16.1,-9,16.1,-11,16,-11,16,-9])
        r=signoff.reference_check(self.p,self.pcb,[])
        self.assertFalse(r["uncovered"])
        self.assertEqual(r["criticalCorridors"]["SCK"]["violations"],1)
        with self.assertRaisesRegex(ValueError,"回流通道"):
            self.check()

    def test_slot_along_trace_edge(self):
        self.rings.append([16,-10.3,"L",17,-10.3,17,-13,16,-13,16,-10.3])
        with self.assertRaisesRegex(ValueError,"回流通道"):
            self.check()

    def test_drills_are_not_ground_copper(self):
        self.pcb["drills"]=[["GND",250,108,12,26]]
        with self.assertRaisesRegex(ValueError,"钻孔"):
            self.check()

    def test_reject_island(self):
        self.pcb["planes"][0]["regions"].append([[1,-1,"L",2,-1,2,-2,1,-2,1,-1]])
        with self.assertRaisesRegex(ValueError,"连通铜区"):
            self.check()

