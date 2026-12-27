"""Offline tests for the priority router, independent copper checks and PCB screening."""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from chippilot import copper, route_rules, routing, signoff


def pad(n, x, y, pin="1", layer=1):
    return dict(net=n, ref="J"+str(x), pin=pin, x=x, y=y, rotation=0, layer=layer, shape=["RECT",24,24])


def config(**values):
    cfg=route_rules.load_rules()
    cfg.update(values)
    return cfg


def pair():
    return [pad(n,x,y) for n,y in (("USB_DP",80),("USB_DM",140)) for x in (70,330)]


class RouteRules(unittest.TestCase):
    def test_rails_first_not_two_pad_first(self):
        pads=[pad(n,x,y) for n,y in (("A",70),("MCLK",170),("3V3",270),("GND",370)) for x in (60,340)]
        pads.append(pad("GND",200,460))
        board=routing.Router(pads,[400,540]).run()
        self.assertEqual(board["order"],["GND","3V3","MCLK","A"])
        self.assertEqual([(p["role"],p["width"]) for p in board["paths"][:2]],[("trunk",20),("branch",14)])
        self.assertEqual(board["audit"]["topology"],"connected")
        self.assertEqual(len(board["attempts"]),3)

    def test_prefer_short_t_branch(self):
        data=routing.Router([pad("A",60,100),pad("A",340,100),pad("A",200,180)],[400,240]).run()
        self.assertEqual(data["audit"]["length"],360)
        self.assertEqual(data["lines"][1][2:4],[200,100])

    def test_current_table_gates_width_and_drop(self):
        cfg=config(nets={"VCC":{"currentA":1.2}})
        pads=[pad("VCC",60,100),pad("VCC",340,100)]
        with self.assertRaisesRegex(ValueError,"载流"):
            routing.Router(pads,[400,240],cfg=cfg)
        cfg["currentBands"]=[[.5,12],[2,24]]
        cfg["nets"]["VCC"].update(sheetMilliOhm=0.5,viaMilliOhm=2,maxDropMv=10)
        board=routing.Router(pads,[400,240],cfg=cfg).run()
        self.assertEqual(board["lines"][0][-1],24)
        self.assertEqual(board["audit"]["stats"]["VCC"]["dropEstimateMv"],7)
        cfg["nets"]["VCC"]["maxDropMv"]=1
        with self.assertRaisesRegex(ValueError,"压降"):
            routing.Router(pads,[400,240],cfg=cfg).run()

    def test_pair_requires_pitch_and_verified_endpoints(self):
        with self.assertRaisesRegex(ValueError,"差分"):
            routing.Router(pair(),[400,240])
        group=dict(mode="pair",nets=["USB_DP","USB_DM"],pitch=60,maxSkew=1)
        cfg=config(groups=[group])
        board=routing.Router(pair(),[400,240],cfg=cfg).run()
        self.assertEqual(len(board["lines"]),2)
        self.assertEqual(board["audit"]["matches"][0]["skew"],0)
        group["pitch"]=50
        with self.assertRaisesRegex(ValueError,"中心距"):
            routing.Router(pair(),[400,240],cfg=cfg).run()

    def test_group_does_not_cross_keepout(self):
        cfg=config(groups=[dict(mode="pair",nets=["USB_DP","USB_DM"],pitch=60,maxSkew=1)],
                   keepouts=[[180,60,200,95]])
        with self.assertRaisesRegex(ValueError,"通道受阻"):
            routing.Router(pair(),[400,240],cfg=cfg).run()

    def test_parallel_bus_and_matched_length_fail_closed(self):
        pads=[pad(n,x,y) for n,y in (("D0",80),("D1",140)) for x in (70,330)]
        cfg=config(groups=[dict(mode="bus",nets=["D0","D1"],pitch=60,maxSkew=2)])
        board=routing.Router(pads,[400,240],cfg=cfg).run()
        self.assertTrue(all(l[3]==l[5] for l in board["lines"]))
        cfg["groups"][0]["mode"]="match"
        pads[-1]["x"]-=40
        with self.assertRaisesRegex(ValueError,"长度差超限"):
            routing.Router(pads,[400,240],cfg=cfg).run()

    def test_via_and_length_budget(self):
        pads=[pad("A",60,100),pad("A",340,100,layer=2)]
        with self.assertRaisesRegex(ValueError,"找不到"):
            routing.Router(pads,[400,240],cfg=config(nets={"A":{"maxVias":0}})).run()
        with self.assertRaisesRegex(ValueError,"超出长度"):
            routing.Router(pads,[400,240],cfg=config(nets={"A":{"maxLength":100}})).run()

    def test_custom_rules_reject_typos_and_unknown_net(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"rules.json"
            for body in ('{"widht":99}', '{"edge":1}','{"gap":7,"gap":8}', '{"passes":0}'):
                p.write_text(body,encoding="utf8")
                with self.assertRaises(ValueError):
                    route_rules.load_rules(p)
            p.write_text(json.dumps({"nets":{"VCC":{"root":"J60.1"}}}),encoding="utf8")
            with self.assertRaisesRegex(ValueError,"不存在"):
                route_rules.resolve(route_rules.load_rules(p),["A"])

    def test_short_open_and_clearance_caught_independently(self):
        pads=[pad(n,x,y) for n,y in (("A",80),("B",160)) for x in (70,330)]
        data=routing.Router(pads,[400,240]).run()
        broken=deepcopy(data)
        broken["lines"].pop()
        with self.assertRaisesRegex(ValueError,"开路"):
            copper.audit(broken,pads)
        crossed=deepcopy(data)
        crossed["lines"].append(["A",1,160,80,160,180,7])
        with self.assertRaisesRegex(ValueError,"间距"):
            copper.audit(crossed,pads)
        data["keepouts"]=[[175,75,200,90]]
        with self.assertRaisesRegex(ValueError,"禁布"):
            copper.audit(data,pads)

    def test_reference_sampling_detects_slot(self):
        p=dict(reference="GND",rules={"CLK":{"class":"clock"}},bounds=[400,200])
        rings=[[3,-3,"L",37,-3,37,-17,3,-17,3,-3]]
        pcb=dict(planes=[dict(net="GND",layer=2,style="solid",regions=[rings])],
                 tracks=[["CLK",1,60,100,340,100,8]])
        self.assertEqual(signoff.reference_check(p,pcb,[])["status"],"screened")
        rings.append([16,-6,"L",20,-6,20,-14,16,-14,16,-6])
        self.assertGreater(signoff.reference_check(p,pcb,[])["uncovered"]["CLK"],0)

    def test_silk_and_neighbour_warnings(self):
        pads=[pad("D0",80,80)]
        self.assertTrue(signoff.silk_check([["J80",75,100,40,0,3,3]],pads)["issues"])
        self.assertFalse(signoff.silk_check([["J80",110,100,40,0,3,3]],pads)["issues"])
        rules=route_rules.resolve(config(),{"D0","D1"})
        risks=signoff.parallel_risks(dict(groups=[],rules=rules),
            dict(tracks=[["D0",1,60,80,340,80,8],["D1",1,60,100,340,100,8]]))
        self.assertEqual(risks[0]["gapMil"],12)

    def test_orthogonal_roundoff_only(self):
        p=pad("A",80,80)
        p["rotation"]=-90.00000000000001
        copper.pad_box(p)
        with self.assertRaises(ValueError):
            copper.pad_box(dict(p,rotation=91))
