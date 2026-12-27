"""Independent acceptance tests for routing order, spacing and copper tapers."""
import json
import tempfile
import unittest
from pathlib import Path
from copy import deepcopy

from chippilot import copper, design, pcb_view, route_rules, routing, routing_policy, teardrops


def config(**data):
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/"rules.json"
        path.write_text(json.dumps(data),encoding="utf8")
        return route_rules.load_rules(path)


def pad(ref, net, x, y, pin="1", layer=1):
    return dict(ref=ref,net=net,pin=pin,x=x,y=y,rotation=0,layer=layer,shape=["RECT",32,32])


def wire(**data):
    return routing.Router([pad("J1","N",70,150),pad("J2","N",530,150)],
                          [600,340],cfg=config(**data)).run()


class RoutingPolicy(unittest.TestCase):
    def test_current_profile_envelope(self):
        for a,w in ((.65,10),(.651,40),(2.3,40)):
            cfg=config(currentProfile="25C-1oz",nets={"5V":{"currentA":a,"width":8}})
            r=route_rules.resolve(cfg,["5V"])["5V"]
            self.assertEqual((r["width"],r["branch"]),(w,w))
        cfg=config(currentProfile="25C-1oz",nets={"5V":{"currentA":2.3,"branchCurrentA":.5}})
        r=route_rules.resolve(cfg,["5V"])["5V"]
        self.assertEqual((r["width"],r["branch"]),(40,12))
        cfg["nets"]["5V"]["currentA"]=2.31
        with self.assertRaisesRegex(ValueError,"载流"):
            route_rules.resolve(cfg,["5V"])

    def test_invalid_policy(self):
        for bad in (dict(currentProfile="25C-1oz",currentBands=[[1,10]]),
                    dict(threeW=2.9),dict(mountingHoles=[[20,-1,25]]),
                    dict(teardrops="off"),dict(strictSignals=1),dict(criticalRefs=[""])):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                config(**bad)

    def test_local_density_and_critical_priority(self):
        pads=[pad(ref,n,x,y) for ref,y,n in (("U1",80,"A"),("U2",380,"X"),("U3",450,"Y"))
              for x,ref in ((70,ref),(530,"J"+ref))]
        a=routing.Router(pads,[600,540],cfg=config(densityRadius=100)).run()
        self.assertNotEqual(a["order"][0],"A")
        self.assertEqual(a["priority"]["X"]["density"],2)
        b=routing.Router(pads,[600,540],cfg=config(densityRadius=100,criticalRefs=["U1"])).run()
        self.assertEqual(b["order"][0],"A")
        self.assertEqual(b["priority"]["A"]["criticalRefs"],["U1"])
        self.assertEqual(b["quality"]["topSignalPercent"],100)
        with self.assertRaisesRegex(ValueError,"关键器件"):
            wire(criticalRefs=["U404"])

    def test_fast_classes(self):
        for key,name in [("SYNC","clock"),("FRAME_STROBE","clock"),("RF_TX","sensitive"),
                         ("ADC1","sensitive"),("DDR_DQ3","highSpeed")]:
            self.assertEqual(route_rules.classify(key),name)

    def test_pitch_and_crossing(self):
        cfg=config()
        path=dict(rules=route_rules.resolve(cfg,["A","B"]),threeW=3,strictSignals=True)
        base=["A",1,40,80,160,80,7]
        def quality(z,x,y,u,v):
            return routing_policy.trace_quality(path,[base,["B",z,x,y,u,v,7]])
        for q,k in ((quality(1,40,100,200,100),"pitchExceptions"),
                    (quality(2,40,100,200,100),"layerParallel"),
                    (quality(2,40,50,100,110),"obliqueCrossings")):
            self.assertEqual(len(q[k]),1)
            with self.assertRaises(ValueError):
                routing_policy.require_spacing(path,q)
        self.assertFalse(quality(1,40,101,200,101)["pitchExceptions"])
        self.assertEqual(quality(2,90,20,90,140)["orthogonalCrossings"],1)
        path["groups"]=[dict(mode="pair",nets=["A","B"])]
        self.assertFalse(quality(1,40,100,200,100)["pitchExceptions"])

    def test_supply_enters_decoupler_before_load(self):
        pads=[pad("J1","VCC",70,150),pad("C1","VCC",360,150),
              pad("C1","GND",360,230,"2"),pad("U1","VCC",460,150)]
        cfg=config(nets={"VCC":{"root":"J1.1","trunkEnd":"U1.1"}},decoupling={"C1":"U1.1"})
        b=routing.Router(pads,[560,330],cfg=cfg).run()
        self.assertEqual(b["paths"][0]["role"],"bypass")
        self.assertEqual(b["paths"][0]["vias"],0)
        trunk=next(r for r in b["paths"] if r["role"]=="trunk")
        self.assertEqual(b["lines"][trunk["first"]][2:6],[70,150,360,150])

    def test_mounting_hole_and_edge(self):
        a=wire(mountingHoles=[[300,150,60]],holeClearance=30)
        self.assertIn([240,90,360,210],a["keepouts"])
        self.assertGreater(len(a["lines"]),1)
        with self.assertRaisesRegex(ValueError,"安装孔"):
            wire(mountingHoles=[[20,20,50]])

    def test_teardrop_readback(self):
        a=wire()
        self.assertEqual(a["dropReport"]["count"],2)
        pcb=dict(tracks=a["lines"],drills=a["vias"],teardrops=deepcopy(a["teardrops"]))
        pcb["teardrops"][0][-1].reverse()
        copper.verify_geometry(a,pcb)
        pcb["teardrops"][0][-1][1][0]+=.25
        with self.assertRaisesRegex(ValueError,"泪滴"):
            copper.verify_geometry(a,pcb)
        self.assertFalse(wire(teardrops=False)["teardrops"])

    def test_teardrops_on_both_via_entries(self):
        a=wire()
        a.update(lines=[["N",1,70,150,300,150,7],["N",2,300,150,530,150,7]],
                 vias=[["N",300,150,12,26]])
        taps,report=teardrops.generate(a,[])
        self.assertEqual(report["viaEntries"],2)
        self.assertEqual({z for _,z,_ in taps},{1,2})
        a["rules"]["N"]["impedanceOhm"]=50
        self.assertFalse(teardrops.generate(a,[])[0])

    def test_tapers_skip_blocked_copper(self):
        a=wire()
        a["keepouts"]=[[87,140,115,160]]
        _,report=teardrops.generate(a,[pad("J1","N",70,150)])
        self.assertEqual(report["count"],0)
        self.assertGreater(report["skipped"]["shapeOrClearance"],0)



    def test_offline_preview_escapes_net_names(self):
        with tempfile.TemporaryDirectory() as td:
            dest=Path(td)/"preview.html"
            pcb_view.save(dest,[dict(title="</script><img>")])
            html=dest.read_text(encoding="utf8")
            self.assertNotIn("=DATA;",html)
            self.assertNotIn("</script><img>",html)
            self.assertIn("const boards=[",html)

    def test_bus_must_have_consistent_pitch_and_direction(self):
        pads=[pad(prefix+net,net,x,y) for net,y in [("A",200),("B",260),("C",80)]
              for prefix,x in [("L",70),("R",530)]]
        cfg=config(groups=[dict(nets=["A","B","C"],pitch=60,maxSkew=1,mode="bus")])
        with self.assertRaisesRegex(ValueError,"中心距"):
            routing.Router(pads,[600,340],cfg=cfg).run()

    def test_oled_holes_follow_footprint_rotation_and_margin(self):
        from unittest.mock import patch
        cfg=config(holeClearance=40)
        plan=dict(bounds=[3000,2000],positions={"U2":[1200,900]},rotations={"U2":90})
        with patch.object(design,"Router") as router:
            design._route({"pads":[]},plan,["U2"],cfg)
        guards=router.call_args.args[2]
        self.assertEqual(len(guards),4)
        self.assertEqual(guards[0],(1200+22.05,900+458.66,91))
