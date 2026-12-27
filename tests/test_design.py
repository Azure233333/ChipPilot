"""All tests here run offline. The live CLI smoke test is in docs/DESIGN.md."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chippilot import design, eda_source, routing


CASES = design.ROOT / "examples" / "reconcile"
IOC = CASES / "firmware" / "Loopback.ioc"
NETLIST = CASES / "rerouted.net"


def pad(x, y, net="A", layer=1):
    return dict(x=x, y=y, net=net, layer=layer, rotation=0, ref="J1", pin="1",
                shape=["RECT", 24, 24])


class CopperTests(unittest.TestCase):
    def test_straight_and_repeatable(self):
        def run():
            return routing.Router([pad(60, 100), pad(240, 100)], (300, 200)).run()
        data = run()
        self.assertEqual(data, run())
        self.assertEqual(data["lines"], [["A", 1, 240, 100, 60, 100, routing.WIDTH]])
        self.assertFalse(data["vias"])

    def test_obstacle_and_drill_clearance(self):
        data = routing.Router([pad(60, 100), pad(240, 100), pad(150, 100, "", 12)],
                              (300, 200)).run()
        self.assertGreater(len(data["lines"]), 1)
        for _, _, x, y, xx, yy, _ in data["lines"]:
            self.assertTrue(x == xx or y == yy or abs(x-xx) == abs(y-yy))
            for i in range(51):
                self.assertGreater(max(abs(x+(xx-x)*i/50-150), abs(y+(yy-y)*i/50-100)), 22)

    def test_via_is_not_inside_a_pad(self):
        data = routing.Router([pad(60, 100), pad(240, 100, layer=2)], (300, 200)).run()
        self.assertEqual({line[1] for line in data["lines"]}, {1, 2})
        self.assertEqual(len(data["vias"]), 1)
        self.assertTrue(90 < data["vias"][0][1] < 210)

    def test_no_escape_stops(self):
        pads = [pad(60, 100), pad(240, 100)]
        with self.assertRaisesRegex(ValueError, "找不到"):
            routing.Router(pads, (300, 200), [(150, y, 12) for y in range(0, 200, 20)]).run()
        with self.assertRaisesRegex(ValueError, "板框"):
            routing.Router([pad(5, 80)], (200, 200))
        with self.assertRaisesRegex(ValueError, "非正交"):
            routing.Router([dict(pad(50, 80), rotation=45)], (200, 200))

    def test_copper_split_merge_and_overlap(self):
        plan = dict(lines=[["A",1,10,10,20,20,7],["A",1,20,20,30,30,7],
                           ["A",1,20,20,20,80,7],["A",1,20,50,20,80,7]], vias=[])
        board = dict(tracks=[["A",1,30,30,10,10,7],["A",1,20,20,20,50,7],
                             ["A",1,20,50,20,80,7]], drills=[])
        routing.verify_geometry(plan,board)
        for i, value in [(0, "B"), (1, 2), (2, 21), (5, 79), (6, 8)]:
            original = board["tracks"][-1][i]
            board["tracks"][-1][i] = value
            with self.assertRaises(ValueError):
                routing.verify_geometry(plan,board)
            board["tracks"][-1][i] = original
        with self.assertRaisesRegex(ValueError, "过孔"):
            routing.verify_geometry(plan,dict(board,drills=[["A",30,30,12,26]]))

    def test_editor_uses_primitives_only_for_routing(self):
        scripts = "\n".join(f.read_text(encoding="utf8") for f in design.JS.glob("*.js"))
        self.assertNotRegex(scripts.lower(), r"auto[_. ]*(?:rout|layout)|pcb_router|pcb_routing")
        self.assertIn("eda.pcb_PrimitiveLine", scripts)
        self.assertIn("eda.pcb_PrimitiveVia", scripts)


class DesignFilesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.raw = NETLIST.read_text(encoding="utf8")
        self.index = design.sch_map({"net": self.raw})

    def test_ioc_realign_and_no_op(self):
        move, = design.align_gpio(IOC, self.raw, self.index)
        self.assertEqual((move["ref"], move["net"], move["fromPin"], move["toPin"]),
                         ("U1", "PROBE_IN", "17", "19"))
        self.index["U1", "19"] = self.index.pop(("U1", "17"))
        self.assertEqual(design.align_gpio(IOC, self.raw, self.index), [])

    def test_busy_and_reserved_pins_stop(self):
        self.index["U1", "19"] = "OCCUPIED"
        with self.assertRaisesRegex(ValueError, "已用"):
            design.align_gpio(IOC, self.raw, self.index)
        self.index["U1", "33"] = self.index.pop(("U1", "17"))
        del self.index["U1", "19"]
        with self.assertRaisesRegex(ValueError, "保留"):
            design.align_gpio(IOC, self.raw, self.index)

    def test_invalid_targets_stop(self):
        with self.assertRaises(ValueError):
            design.build(NETLIST, ioc=IOC, rename=["PROBE_IN", "TX"], output=self.tmp)
        with self.assertRaises(ValueError):
            design.build(NETLIST, rename=["PROBE_IN", 'TX"()'], output=self.tmp)
        self.assertFalse(list(self.tmp.iterdir()))

    def test_r1_starts_without_wires(self):
        project, nets = eda_source.generate(design.DEMO, self.tmp)
        self.assertEqual(set(nets), set(eda_source.R1))
        self.assertEqual(sum(bool(net) for row in nets.values() for net in row.values()), 34)
        self.assertEqual(project.suffix, ".eprj3")
        text = next(self.tmp.rglob("*.esch2")).read_text(encoding="utf8")
        self.assertNotIn('"type":"WIRE"', text)
        self.assertEqual(text.count('"type":"COMPONENT"'), 13)

    def test_text_style_compatibility_preserves_other_records(self):
        path = self.tmp / "P1.esch2"
        old = b'{"type":"TEXT"}||{"value":"a||b"}|\r\n'
        other = b'{"type":"TEXT"}||{"value":"preserve","strikeout":true}|\n'
        path.write_bytes(old+other)
        for _ in range(2):
            eda_source.complete_text_style(self.tmp)
            self.assertEqual(path.read_bytes(), b'{"type":"TEXT"}||{"value":"a||b","strikeout":false}|\r\n'+other)

    def test_conflicting_pin_and_unknown_part(self):
        net = self.tmp / "bad.net"
        for invalid in [self.raw.replace("U1-17", "U1-18"), self.raw.replace("HEADER4", "NO_PART")]:
            net.write_text(invalid, encoding="utf8")
            with self.assertRaises(ValueError):
                eda_source.generate(net, self.tmp)

    def test_error_closes_only_created_session_and_leaves_source(self):
        source = self.tmp / "in.eprj2"
        source.write_bytes(b"untouched")
        def run(args, **kwargs):
            if args[0] == "open":
                target = Path(args[args.index("--path")+1])
                self.assertNotEqual(target, source)
                self.assertEqual(target.read_bytes(), b"untouched")
                target.write_bytes(b"independent")
                return {"sessionId":"ours"}
            raise design.lceda.LcedaError("read error")
        with patch.object(design.lceda, "run", side_effect=run), patch.object(
                design.lceda, "close_session") as close:
            with self.assertRaisesRegex(RuntimeError, "read error"):
                design.build(source, output=self.tmp)
            close.assert_called_once_with("ours")
        self.assertEqual(source.read_bytes(), b"untouched")
        report = json.loads(next(self.tmp.glob("*/report.json")).read_text(encoding="utf8"))
        self.assertEqual(report["status"], "failed")
        self.assertTrue(report["originalUnchanged"])
