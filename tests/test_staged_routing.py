"""Layout handoff, recovery and copy-only routing contracts."""
import json
from copy import deepcopy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

from chippilot import compose, design, idea_delivery as delivery, idea_tools, idea_cli
from tests import test_idea as api_tests


class BoardGuards(unittest.TestCase):
    def setUp(self):
        pads=[dict(ref="R1",pin="1",x=140,y=120,net="A",layer=1,shape=["RECT",50,50],rotation=0)]
        self.placed=dict(positions={"R1":[140,120]},pads=deepcopy(pads),bounds=[500,400])
        self.pcb=dict(padGeometry=pads,pads=[["R1","1","A"]],lines=0,vias=0,tracks=[],drills=[],
                      extra=dict(Pad=1,Polyline=1,Arc=0,Region=0,Fill=0,Pour=0),
                      outlines=[dict(polygon=dict(polygon=[0,0,"L",500,0,500,-400,0,-400,0,0]))])

    def check(self):
        return design.unwired_layout(self.pcb,self.placed,{("R1","1"):"A"})

    def test_footprint_pad_is_not_extra_copper(self):
        self.assertEqual(self.check()["count"],1)

    def test_existing_copper_and_extra_pads(self):
        for key in ("Arc","Region","Fill","Pour","Pad","Polyline"):
            with self.subTest(key=key),patch.dict(self.pcb["extra"],{key:self.pcb["extra"][key]+1}):
                with self.assertRaises(ValueError):
                    self.check()
        for key in ("lines","vias","drills","tracks"):
            with self.subTest(key=key),patch.dict(self.pcb,{key:1}):
                with self.assertRaises(ValueError):
                    self.check()

    def test_board_or_footprint_changed(self):
        for key,val in [("x",150),("net","B"),("shape",["ELLIPSE",50,50]),("rotation",90)]:
            with self.subTest(key=key),patch.dict(self.pcb["padGeometry"][0],{key:val}):
                with self.assertRaises(ValueError):
                    self.check()
        self.pcb["outlines"][0]["polygon"]["polygon"][3]=501
        with self.assertRaises(ValueError):
            self.check()


class Workflow(unittest.TestCase):
    def run_build(self,root,*,options=None,fail=False):
        events=[]
        def stage(name,value=None):
            def run(*args,**kwargs):
                events.append(name)
                if name=="BOM" and fail:
                    raise ValueError("采购表未生成")
                return value
            return run
        draft=dict(directory=str(root/"Project"),stage="layout")
        with patch.object(idea_tools,"generate_cube",stage("CubeMX")), \
             patch.object(idea_tools,"check_cube",stage("HAL")), \
             patch.object(idea_tools,"build_keil",stage("Keil")), \
             patch.object(design,"build",side_effect=stage("layout",{})) as gen, \
             patch.object(delivery,"deliver",stage("BOM",draft)), \
             patch.object(delivery,"route_layout",side_effect=stage("route",dict(stage="routed"))) as route:
            args=dict(output=root,on_layout=stage("saved"))
            if fail:
                with self.assertRaisesRegex(ValueError,"采购表"):
                    delivery.build(compose.plan("每秒闪灯"),**args)
                route.assert_not_called()
                return
            result=delivery.build(compose.plan("每秒闪灯"),**args,**(options or {}))
            self.assertTrue(gen.call_args.kwargs["layout_only"])
            expected=["CubeMX","HAL","Keil","layout","BOM","saved"]
            if options is None:
                expected+=["route"]
                self.assertEqual(result["stage"],"routed")
                self.assertEqual(route.call_args.args[0],draft["directory"])
            else:
                route.assert_not_called()
                self.assertEqual(result["stage"],"layout")
            self.assertEqual(events,expected)

    def test_auto_default_after_bom(self):
        with TemporaryDirectory() as td:
            self.run_build(Path(td))

    def test_layout_only(self):
        with TemporaryDirectory() as td:
            self.run_build(Path(td),options={"auto_route":False})

    def test_bom_failure_never_routes(self):
        with TemporaryDirectory() as td:
            self.run_build(Path(td),fail=True)

    def test_prevent_changed_draft_before_eda(self):
        with TemporaryDirectory() as td,patch.object(design,"build") as run:
            root=Path(td)
            path=root/"LCSC.csv"
            path.write_bytes(b"original")
            manifest=root/"layout-manifest.json"
            design.store(manifest,delivery.layout_files(root))
            stamp=design.digest(manifest)
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"底稿内容"):
                delivery.route_layout(root)
            design.store(manifest,delivery.layout_files(root))
            with self.assertRaisesRegex(ValueError,"底稿内容"):
                delivery.route_layout(root,expected_digest=stamp)
            run.assert_not_called()

    def test_route_only_cli_skips_compiler(self):
        result=dict(directory="folder",stage="routed",review="warn",build={"note":"ok"},
                    board={"warnings":[]},routing={"initialUnrouted":12})
        with patch.object(delivery,"route_layout",return_value=result) as route, \
             patch.object(idea_tools,"generate_cube") as cube,patch("builtins.print"):
            self.assertEqual(idea_cli.main(["--route","folder"]),0)
            self.assertEqual(route.call_args.args[0],Path("folder"))
            cube.assert_not_called()


class ResumeHTTP(unittest.TestCase):
    setUpClass=classmethod(api_tests.IdeaAPI.setUpClass.__func__)
    tearDownClass=classmethod(api_tests.IdeaAPI.tearDownClass.__func__)
    post=api_tests.IdeaAPI.post

    def test_reject_untrusted_requests(self):
        for action,body in [("route",{"id":"unknown"}),("route",{"id":"abc","path":"outside"}),
                            ("build",{"autoRoute":"true","plan":compose.plan("每秒闪灯")})]:
            with self.assertRaises(HTTPError):
                self.post(action,body)
        with self.assertRaises(HTTPError) as err:
            self.post("route",{"id":"test"},"wrong")
        self.assertEqual(err.exception.code,403)

    def test_failed_route_keeps_layout_downloadable(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            folder=root/"Project"
            folder.mkdir()
            (folder/"layout-manifest.json").write_bytes(b"{}")
            (root/"ChipIdea.zip").write_bytes(b"draft")
            def start(*args,on_layout,**kwargs):
                on_layout(dict(directory=str(folder),stage="layout"))
                raise ValueError("test failure")
            with patch.object(delivery,"build",side_effect=start),self.assertRaises(HTTPError) as err:
                self.post("build",{"plan":compose.plan("每秒闪灯")})
            d=json.loads(err.exception.read())
            self.assertFalse(d["ok"])
            handle=dict(id=d["layout"]["id"])
            self.assertEqual(self.post("download",handle),b"draft")
            self.assertFalse(design.LOCK.locked())
            with patch.object(delivery,"route_layout",side_effect=ValueError("retry")) as retry:
                with self.assertRaises(HTTPError):
                    self.post("route",handle)
                self.assertEqual(retry.call_args.args[0],folder)
            (root/"ChipIdea.zip").write_bytes(b"changed")
            with patch.object(delivery,"route_layout") as route,self.assertRaises(HTTPError):
                self.post("route",handle)
            route.assert_not_called()


if __name__=="__main__":
    unittest.main()
