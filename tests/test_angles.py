"""Junctions must survive CAD splitting and reject bad copper independently."""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from chippilot import copper, junctions, route_rules, routing


def line(x,y,u,v,z=1):
    return ["A",z,x,y,u,v,8]


def pin(x,y):
    return dict(net="A",ref="J"+str(x),pin="1",x=x,y=y,layer=1,
                shape=["RECT",24,24],rotation=0)


class AngleTests(unittest.TestCase):
    def test_elbow_and_fork_fail_hard(self):
        for segment in (line(100,80,100,180),line(100,80,60,120)):
            with self.assertRaisesRegex(ValueError,"直角|锐角"):
                junctions.bevels([line(20,80,100,80),segment],8)
        fork=[line(20,80,200,80),line(100,80,60,120)]
        self.assertEqual(copper.corner_stats(fork)["junctionAcute"],1)
        with self.assertRaisesRegex(ValueError,"锐角"):
            junctions.bevels(fork,8)
        turns=[line(20,80,100,80),line(100,80,140,120)]
        self.assertEqual(copper.corner_stats(turns)["turns45"],1)
        self.assertFalse(junctions.bevels(turns,8))

    def test_tee_and_cross_detected_even_without_splits(self):
        trunk=line(20,80,240,80)
        arm=line(130,80,130,180)
        bends=junctions.bevels([trunk,arm],8)
        other=junctions.bevels([line(240,80,130,80),line(130,80,20,80),arm],8)
        self.assertEqual(bends,other)
        self.assertEqual(len(bends),2)
        for n,z,(centre,a,b) in bends:
            self.assertEqual(centre,[130,80])
            self.assertAlmostEqual(abs(a[0]-b[0]),abs(a[1]-b[1]))
        self.assertEqual(len(junctions.bevels([trunk,line(130,10,130,180)],8)),4)
        self.assertEqual(junctions.bevels([trunk,line(130,10,130,180,2)],8),[])

    def test_diagonal_tee_and_short_spur(self):
        bends=junctions.bevels([line(40,40,200,200),line(100,100,180,20)],8)
        self.assertEqual(len(bends),2)
        for _,_,(_,a,b) in bends:
            self.assertTrue(a[0]==b[0] or a[1]==b[1])
        with self.assertRaisesRegex(ValueError,"分支太短"):
            junctions.bevels([line(30,80,200,80),line(100,80,100,84)],8)

    def test_geometry_requires_same_layer_net_and_outline(self):
        plan=dict(lines=[line(20,80,240,80),line(130,80,130,180)],vias=[])
        plan["bevels"]=junctions.bevels(plan["lines"],8)
        pcb=dict(tracks=plan["lines"],drills=[],bevels=deepcopy(plan["bevels"]))
        pcb["bevels"][0][-1].reverse()
        copper.verify_geometry(plan,pcb)
        for i,bad in ((0,"B"),(1,2),(2,[[0,0],[1,1],[3,1]])):
            altered=deepcopy(pcb)
            altered["bevels"][0][i]=bad
            with self.assertRaisesRegex(ValueError,"倒角"):
                copper.verify_geometry(plan,altered)
        pcb["bevels"].pop()
        with self.assertRaisesRegex(ValueError,"倒角"):
            copper.verify_geometry(plan,pcb)

    def test_bevels_participate_in_clearance_and_connectivity_checks(self):
        pads=[pin(60,100),pin(340,100),pin(200,180)]
        result=routing.Router(pads,[400,240]).run()
        self.assertEqual(result["audit"]["corners"]["beveledSectors"],2)
        copper.audit(result,pads)
        # Box clears both original traces, but clips their diagonal copper bevel.
        result["keepouts"]=[[211,111,214,114]]
        with self.assertRaisesRegex(ValueError,"禁布"):
            copper.audit(result,pads)
        result["keepouts"]=[]
        result["bevels"].clear()
        with self.assertRaisesRegex(ValueError,"未倒角"):
            copper.audit(result,pads)

    def test_no_unchecked_turn_from_damaged_route(self):
        pads=[pin(60,100),pin(340,100)]
        plan=routing.Router(pads,[400,240]).run()
        plan["lines"]=[["A",1,x,y,u,v,7] for x,y,u,v in
                       [(60,100,160,100),(160,100,160,160),(160,160,220,100),(220,100,340,100)]]
        with self.assertRaisesRegex(ValueError,"直角"):
            copper.audit(plan,pads)

    def test_bevel_setting_cannot_disable_safety(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/"rules.json"
            for value in (0,True,21,"skip"):
                src.write_text(json.dumps({"junctionBevel":value}),encoding="utf8")
                with self.assertRaises(ValueError):
                    route_rules.load_rules(src)

