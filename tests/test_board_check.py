"""Offline v0.8 regressions. Do not launch an editor or access any COM port."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from chippilot import board_check, design, findings, restore, studio
from chippilot.routing_policy import trace_quality


def fixture():
    ref=restore.baseline("R1")
    path=ref["routes"]
    pads=ref["pads"]
    tracks=deepcopy(path["lines"])
    for t in tracks:
        if t[:6]==["PROBE_IN",1,1970,890,1700,890]:
            t[4]=1825
            break
        if t[:6]==["PROBE_IN",1,1700,890,1970,890]:
            t[2]=1825
            break
    else:
        raise AssertionError("reference track missing")
    net={}
    for p in pads:
        if p["net"]:
            net.setdefault(p["net"],[]).append(p["ref"]+"-"+p["pin"])
    text="".join("(\n"+name+"\n"+"\n".join(ends)+"\n)\n" for name,ends in net.items())
    pcb=dict(tracks=tracks,drills=deepcopy(path["vias"]),bevels=path["bevels"],
             teardrops=path["teardrops"],padGeometry=deepcopy(pads),
             pads=[[p["ref"],p["pin"],p["net"]] for p in pads],
             planes=[dict(net=n,layer=z,style=s,outline=o) for n,z,s,o in ref["outlines"]],
             drc=[dict(name="Connection Error")],unrouted=1)
    rat=dict(items=[dict(net="PROBE_IN",start=dict(x=1700,y=-890),
                         end=dict(x=1825,y=-890),length=125)],total=1)
    outline=dict(polygon=dict(polygon=[0,0,"L",2300,0,2300,-1600,0,-1600,0,0]))
    return ref,dict(sch=dict(net=text,drc=[]),pcb=pcb,ratlines=rat,outlines=[outline])


class TestExistingBoard(unittest.TestCase):
    def test_export_roundtrip_windows_and_unix(self):
        _,case=fixture()
        with tempfile.TemporaryDirectory() as temp:
            job=Path(temp)
            for ending in ("\r\n","\n"):
                text=case["sch"]["net"].replace("\n",ending)
                design.export_netlist(job,{"net":text})
                out=job/"schematic.net"
                self.assertEqual(out.read_bytes(),text.encode("utf8"))
                self.assertEqual(len(design.sch_map({"net":out.read_text(encoding="utf8")})),34)

    def test_missing_pin_and_unexpected_pad(self):
        pcb={"pads":[["U1","3","Y"],["U1","3","Z"]],"padGeometry":[]}
        diff=findings.compare({("U1","2"):"X"},pcb)
        self.assertEqual([f["pin"] for f in diff],["U1.2","U1.3"])
        self.assertEqual(diff[1]["actual"],["Y","Z"])
        self.assertIsNone(diff[0]["xy"])

    def test_drc_and_ratline_units(self):
        _,case=fixture()
        pcb=case["pcb"]
        pcb["ratlines"]=case["ratlines"]
        pcb["drc"]=[dict(list=[dict(list=[dict(errorType="Connection Error",
                         pos=dict(x=176.25,y=-89),net="PROBE_IN")])])]
        issues=findings.issues(pcb,[],{})
        self.assertEqual([i["kind"] for i in issues],["rat","drc"])
        self.assertEqual(issues[0]["xy"],[1762.5,890])
        self.assertEqual(issues[1]["xy"],[1762.5,890])
        self.assertIn("3.175",issues[0]["detail"])

    def test_incomplete_ratline_list(self):
        self.assertEqual(findings.issues(dict(drc=[],unrouted=1),[],{})[0]["kind"],"rat")

    def test_three_w_midpoint(self):
        plan=dict(rules={n:{"class":"signal"} for n in ("a","b")})
        lines=[["a",1,100,30,200,30,8],["b",1,160,50,110,50,8]]
        r=trace_quality(plan,lines,locate=True)
        self.assertEqual(r["pitchExceptions"][0]["xy"],[135,40])
        self.assertNotIn("xy",trace_quality(plan,lines)["pitchExceptions"][0])

    def test_inspection_preserves_board_origin(self):
        p=dict(outlines=[dict(polygon=dict(polygon=[-50,50,"L",150,50,150,-50,-50,-50,-50,50]))])
        self.assertEqual(board_check.frame(p,[],[])[:2],([-50,-50],[200,100]))

    def test_pin_match_does_not_hide_open(self):
        _,case=fixture()
        case["pcb"].update(ratlines=case["ratlines"],outlines=case["outlines"])
        b=board_check.analyse(case,"test","R1")
        self.assertTrue(b["netlistVerified"])
        self.assertEqual(b["unrouted"],1)
        self.assertEqual(b["findings"][0]["kind"],"rat")
        self.assertEqual(b["status"],"review")

    def test_real_inspection_fixtures(self):
        samples=studio.load(design.ROOT/"examples/studio/boards.json")
        good,cut,wrong,repaired=samples[3:7]
        self.assertEqual([len(v["drc"]) for v in (good,cut,wrong,repaired)],[0,1,3,0])
        self.assertEqual(wrong["differences"][0]["pin"],"J2.2")
        self.assertEqual(wrong["differences"][0]["actual"],["PROBE_ALT"])
        self.assertAlmostEqual(good["length"]-cut["length"],125,places=2)
        self.assertEqual(repaired["restored"]["lengthMil"],125)
        self.assertEqual(repaired["unrouted"],0)

    def test_input_hash_and_no_write_actions(self):
        _,case=fixture()
        case["pcb"].update(ratlines=case["ratlines"],outlines=case["outlines"])
        src=restore.EXAMPLES/"open/ChipPilot.eprj3"
        before={p:design.digest(p) for p in design._files(src)}
        with tempfile.TemporaryDirectory() as temp,patch.object(design,"session") as session:
            invoke=session.return_value.__enter__.return_value
            invoke.return_value=case
            r=board_check.run(src,output=temp)
            invoke.assert_called_once_with("check",{"board":True,"inspect":True})
            self.assertTrue(r["originalUnchanged"])
            job=Path(r["directory"])
            self.assertFalse(studio.verify(job)["geometryVerified"])
            self.assertFalse(any(job.rglob("*.eprj3")))
            self.assertNotEqual(session.call_args.args[0],src)
        self.assertEqual(before,{p:design.digest(p) for p in before})


class TestRestoration(unittest.TestCase):
    def setUp(self):
        self.base,self.case=fixture()
        self.pcb=self.case["pcb"]

    def test_only_exact_gap(self):
        # Synthetic plane records omit polygon contours. Real samples above cover editor verification.
        with patch.object(design,"plane_contacts",return_value={(v[1],v[2]) for v in self.pcb["drills"]}):
            self.assertEqual(restore.propose(self.base,self.case),["PROBE_IN",1,1700,890,1825,890,7])

    def test_wrong_net(self):
        next(p for p in self.pcb["pads"] if p[:2]==["J2","2"])[2]="PROBE_ALT"
        with self.assertRaisesRegex(ValueError,"网络不同"):
            restore.propose(self.base,self.case)

    def test_moved_pad(self):
        self.pcb["padGeometry"][0]["x"]+=1
        with self.assertRaisesRegex(ValueError,"焊盘"):
            restore.propose(self.base,self.case)

    def test_multiple_rats(self):
        self.pcb["unrouted"]=2
        with self.assertRaisesRegex(ValueError,"一处"):
            restore.propose(self.base,self.case)

    def test_extra_drc(self):
        self.pcb["drc"].append({"name":"Clearance Error"})
        with self.assertRaisesRegex(ValueError,"其他"):
            restore.propose(self.base,self.case)

    def test_changed_vias(self):
        self.pcb["drills"][0][1]+=5
        with self.assertRaisesRegex(ValueError,"过孔"):
            restore.propose(self.base,self.case)

    def test_critical_net(self):
        self.base["routes"]["rules"]["PROBE_IN"]["class"]="highSpeed"
        with self.assertRaisesRegex(ValueError,"普通信号"):
            restore.propose(self.base,self.case)

    def test_unrelated_edit(self):
        self.pcb["tracks"].append(["GND",1,100,100,200,100,14])
        with self.assertRaisesRegex(ValueError,"铜线"):
            restore.propose(self.base,self.case)

    def test_partial_netlist_only_retries_reads(self):
        complete=self.case["sch"]
        calls=[]
        def invoke(action,opts):
            calls.append((action,opts))
            return dict(sch=complete)
        with patch("chippilot.design.time.sleep"):
            result=design.confirm_netlist(invoke,{"net":""},design.sch_map(complete),lambda msg:None)
        self.assertEqual(result,complete)
        self.assertEqual(calls,[("check",{"board":False})])

    def test_persistent_difference_stops(self):
        with patch("chippilot.design.time.sleep"),self.assertRaisesRegex(ValueError,"差异引脚"):
            design.confirm_netlist(lambda *a:dict(sch={"net":""}),{"net":""},{("J1","1"):"X"},lambda m:None)

