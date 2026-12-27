"""Offline feedback protocol and routing regressions, no editor, credentials or devices."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from chippilot import ai, iteration, route_ai, routing, route_rules, tidy, studio


def make_router():
    pads=[dict(net="BOARD_PRIVATE",ref="P"+str(x),pin="1",x=x,y=100,layer=1,rotation=0,
               shape=["RECT",24,24]) for x in (60,340)]
    return routing.Router(pads,[400,240],cfg=dict(route_rules.load_rules(),passes=1))


def check(drc=0,gaps=0):
    return dict(drc=[dict(rule="SPACE",details="PRIVATE_PIN")] * drc,unrouted=0,
                screen=dict(reference=dict(uncovered={"BOARD_PRIVATE":gaps},regions=1,
                                           criticalCorridors={"clk":dict(violations=0,minimumMarginMil=9)})))


class Feedback(unittest.TestCase):
    def setUp(self):
        self.config=ai.AIConfig("compatible","fixture","http://127.0.0.1:11111/v1")
        self.report={"iterations":[],"aiRouting":{}}
        self.sent=[]
        self.views=[]

    def run_loop(self,budget=3,issues=(0,),duplicates=False,fail=None):
        spec=route_ai.Request(self.config,"compact","优先 [BOARD_PRIVATE]",budget)
        def plan(config,data,aliases):
            self.sent.append(deepcopy(data))
            if fail==len(self.sent):
                raise ValueError("模拟超时")
            return {"BOARD_PRIVATE":"straight"}
        def inspect(index,candidate):
            count=issues[index] if index<len(issues) else 0
            self.report["iterations"].append(check(count))
            return ((0,count,0),index,"tmp",candidate,None)
        def alternative(factory,path,focus,seed,clean):
            # Simulate splitting the unchanged span to exercise a new editor
            # evaluation and contaminate the DRC with a private diagnostic.
            out=deepcopy(path)
            if not duplicates:
                first=out["lines"][0]
                x=first[2]+(10+len(self.sent)*5)*(1 if first[4]>first[2] else -1)
                out["lines"]=[first[:4]+[x,100,7],first[:2]+[x,100]+first[4:]]+out["lines"][1:]
            return out,"search"
        with patch.object(route_ai,"ask",side_effect=plan),patch.object(iteration,"propose",side_effect=alternative):
            return iteration.cycle(make_router,spec,inspect,self.report,lambda s:None,
                                   lambda:self.views.append(deepcopy(self.report["aiRouting"])))

    def test_feedback_rejects_drc_and_keeps_clean_design(self):
        winner=self.run_loop(4,issues=(0,1,1))
        self.assertEqual(winner[1],0)
        self.assertEqual(len(self.sent),2)
        feedback=self.sent[1]["feedback"]
        self.assertEqual(feedback["history"][0]["result"]["drcGroups"],{"SPACE":1})
        self.assertFalse(feedback["history"][0]["accepted"])
        self.assertEqual(feedback["best"]["drc"],0)
        self.assertNotIn("PRIVATE",str(self.sent))
        self.assertIn("提前结束",self.report["aiRouting"]["stopped"])

    def test_first_request_sees_real_baseline_drc(self):
        winner=self.run_loop(2,issues=(1,0,1))
        self.assertEqual(self.sent[0]["feedback"]["best"]["drc"],1)
        self.assertEqual(self.sent[1]["feedback"]["best"]["drc"],0)
        self.assertEqual(winner[1],1)
        self.assertEqual(self.views[-1]["cycles"][0]["kept"],2)

    def test_no_dirty_winner(self):
        with self.assertRaisesRegex(ValueError,"停止交付"):
            self.run_loop(2,issues=(1,1,1))

    def test_duplicates_are_not_counted_as_editor_checks(self):
        self.run_loop(6,duplicates=True)
        self.assertEqual(len(self.report["iterations"]),1)
        previous=self.sent[-1]["feedback"]["history"][0]["result"]
        self.assertFalse(previous["checked"])
        self.assertNotIn("drc",previous)
        self.assertEqual(previous["failure"],"duplicate")

    def test_late_failure_reports_last_clean_result(self):
        winner=self.run_loop(4,fail=2)
        self.assertEqual(winner[1],0)
        self.assertEqual(self.report["aiRouting"]["requests"],2)
        self.assertIn("模拟超时",self.report["aiRouting"]["stopped"])

    def test_round_bounds_and_old_default(self):
        opts=dict(goal="compact",note="",revision=self.config.revision)
        self.assertEqual(route_ai.from_ui(opts,self.config,True).rounds,1)
        for n in (True,None,-1,0,2.1,7,"3"):
            with self.assertRaises(ValueError):
                route_ai.from_ui(dict(opts,rounds=n),self.config,True)
        self.assertEqual(route_ai.from_ui(dict(opts,rounds=6),self.config,True).rounds,6)

    def test_health_outweighs_fewer_corners(self):
        b=make_router().run()
        t=((0,0,0),0,None,b,None)
        before=iteration.facts(b,check())
        before.update(turns=12,shortSpans=2)
        after=dict(before,turns=8,shortSpans=0)
        self.assertTrue(iteration.improves(t,t,before,after))
        for key,num in (("drc",1),("unrouted",1),("rejectedByReference",True),("minReturnMil",8),
                        ("vias",1),("mil",before["mil"]+1),("corridorFailures",1)):
            with self.subTest(key=key):
                self.assertFalse(iteration.improves(t,t,before,dict(after,**{key:num})))
        self.assertFalse(iteration.improves(t,((0,0,1),0,None,b,None),before,after))

    def test_replay_round_selection(self):
        saved=route_ai.from_ui({"replay":"DeepLoop-Loop"},None,True)
        data=json.loads(saved.source.read_text(encoding="utf8"))["aiRouting"]
        aliases={str(i):f["net"] for i,f in enumerate(item for c in data["cycles"] for item in c["focus"])}
        self.assertEqual(saved.rounds,4)
        for i,c in enumerate(data["cycles"]):
            focus,_=saved.load(data["scope"],aliases,i)
            self.assertEqual(list(focus),[x["net"] for x in c["focus"]])
        with self.assertRaises(ValueError):
            saved.load("wrong",aliases,0)

    def test_grid_runs_keep_grid_endpoints_and_direction(self):
        path=[(1765,1190),(2245,1190),(2300,1135),(2300,895),(2010,605),(2010,580),(1955,525),(1930,525),(1870,465)]
        alternatives=tidy.variations(path,5,"straight")
        self.assertTrue(alternatives)
        for pts in alternatives:
            self.assertEqual((pts[0],pts[-1]),(path[0],path[-1]))
            self.assertLessEqual(tidy.cost(pts),tidy.cost(path))
            for a,b in zip(pts,pts[1:]):
                self.assertFalse(a[0]%5 or a[1]%5)
                dx,dy,length=tidy.direction(a,b)
                self.assertEqual((a[0]+dx*length,a[1]+dy*length),b)
                self.assertGreater(length,0)

    def test_deeploop_did_not_move_critical_routes(self):
        boards=studio.load(Path(__file__).resolve().parents[1]/"examples/studio/boards.json")
        base,latest=boards[0],boards[-1]
        self.assertEqual(latest["aiRouting"]["requests"],4)
        self.assertEqual(latest["screen"]["reference"]["criticalCorridors"],base["screen"]["reference"]["criticalCorridors"])
        self.assertEqual(latest["screen"]["reference"]["uncovered"],{})
        self.assertLess(latest["corners"]["turns45"],base["corners"]["turns45"])
        self.assertLess(latest["short"],base["short"])
        self.assertLess(latest["length"],base["length"])
        self.assertFalse(latest["drc"] or latest["unrouted"])
        self.assertTrue(latest["netlistVerified"])
        from chippilot.copper import copper_coverage
        locked={"GND","3V3","5V",*base["screen"]["critical"]}
        trace=lambda board:copper_coverage([l for l in board["tracks"] if l[0] in locked])
        self.assertEqual(trace(base),trace(latest))
        self.assertEqual(sorted(base["vias"]),sorted(latest["vias"]))


if __name__=="__main__":
    unittest.main()
