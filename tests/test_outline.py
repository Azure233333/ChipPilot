"""Autonomous and mechanical constraints on the board outline."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from chippilot import compose, design, idea_delivery, idea_tools, outline, system_board

EXAMPLES=Path(__file__).resolve().parents[1]/"examples/idea/combo"


class Outline(unittest.TestCase):
    def test_auto_uses_installed_parts(self):
        sizes=set()
        for name in ("core","station","counter","status"):
            d=json.loads((EXAMPLES/(name+".json")).read_text(encoding="utf8"))
            meta=compose.describe(d)["outline"]
            rules=system_board.rules(d)
            self.assertEqual(meta["bounds"],rules["bounds"])
            self.assertEqual(meta["count"],len(system_board.circuit(d)["components"]))
            self.assertEqual(meta["mode"],"auto")
            W,H=rules["bounds"]
            for r,(x,y) in rules["positions"].items():
                w,h=outline._extent(r,rules["rotations"][r])
                self.assertGreaterEqual(min(x-w,y-h,W-x-w,H-y-h),meta["reserveMil"]-.002)
            sizes.add(tuple(meta["mm"]))
        self.assertEqual(len(sizes),4)

    def test_exact_and_rotation(self):
        for query,result,angle in [("板框40×50mm",[40,50],0),("35 毫米 × 45 毫米",[35,45],0),
                                   ("尺寸5cm x 4cm",[50,40],90),("尺寸40*50",[40,50],0)]:
            d=compose.plan("最小开发板，"+query)
            meta=system_board.dimensions(d)
            self.assertEqual(meta["mm"],result)
            self.assertEqual(meta["mode"],"fixed")
            self.assertEqual(meta["rotation"],angle)
            self.assertEqual([round(v*.0254,3) for v in meta["bounds"]],result)

    def test_ai_cannot_override_requested_board(self):
        with patch.object(compose.route_ai,"json_request",return_value='{"profile":"core","mcu":"C8734"}'):
            d=compose.plan("最小开发板，PCB尺寸 40 × 50 mm",object())
        self.assertEqual(compose.describe(d)["outline"]["mm"],[40,50])

    def test_display_size_does_not_set_board(self):
        for query in ["OLED 128x64","OLED 屏幕尺寸 128×64","显示屏 26×14 mm","5*3个测试"]:
            self.assertIsNone(outline.request(query))
        self.assertEqual(outline.request("屏幕 128x64，PCB尺寸 55x60 mm"),[55,60])

    def test_small_or_ambiguous_never_starts_tools(self):
        with patch.object(idea_tools,"generate_cube") as cube:
            with self.assertRaisesRegex(ValueError,"放不下"):
                idea_delivery.build(compose.plan("最小开发板 10×10mm"))
            cube.assert_not_called()
        for s in ("板框39×51mm，尺寸36×50mm","板框50x-8mm","板框1000×500mil","板框300x500mm"):
            with self.subTest(s=s),self.assertRaises(ValueError):
                compose.describe(compose.plan("核心板，"+s))
        for invalid in ([True,35],[25],None,"35x45",[60,float("nan")]):
            with self.assertRaises(ValueError):
                compose.validate(dict(compose.plan("核心板"),sizeMm=invalid))

    def test_outline_tolerance_catches_unexpected_board(self):
        W,H=system_board.dimensions(compose.plan("最小开发板"))["bounds"]
        raw=[0,0,"L",round(W,3),0,W,-H,0,-H,0,0]
        obj=[dict(polygon=dict(polygon=raw))]
        self.assertEqual(design.verify_outline(obj,[W,H]),[33,41])
        raw[3]+=1
        with self.assertRaises(ValueError):
            design.verify_outline(obj,[W,H])
        with self.assertRaises(ValueError):
            design.verify_outline(obj+obj,[W,H])
