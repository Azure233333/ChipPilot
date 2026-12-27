"""v0.8 offline compatibility, reproducibility and local handoff."""
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib import request, error
import zipfile

from chippilot import design, live, preflight, studio, file_picker

ROOT=Path(__file__).resolve().parents[1]
DEMO=ROOT/"examples/design-demo-complex"
BOARD=DEMO/"EDA/DeepLoop/DeepLoop.eprj3"


class Preflight(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        fake=patch.object(preflight.lceda,"find_cli",return_value="test")
        fake.start()
        self.addCleanup(fake.stop)

    def test_no_process_or_output(self):
        with patch.object(design,"session",side_effect=AssertionError):
            for f in (design.DEMO,BOARD):
                r=preflight.inspect(f,output=self.root/"never-created")
                self.assertTrue(r["ready"])
                self.assertTrue(any(c["level"]=="warn" and "电流" in c["title"] for c in r["checks"]))
        self.assertFalse(any(self.root.iterdir()))

    def test_empty_vs_occupied_board(self):
        import shutil
        folder=self.root/"copied"
        shutil.copytree(BOARD.parent,folder)
        with next((folder/"pcb").glob("*.epcb2")).open("a",encoding="utf8") as f:
            f.write('\n{"type":"VIA"}||{}|\n')
        r=preflight.inspect(folder/BOARD.name)
        self.assertFalse(r["ready"])
        self.assertIn("VIA",r["checks"][-1]["detail"])

    def test_archive_preserves_unsupported_attachment(self):
        f=self.root/"example.epro2"
        with zipfile.ZipFile(f,"w") as z:
            z.writestr("board.epru",'{"type":"DOCHEAD"}||{"docType":"BLOB"}|')
        before=f.read_bytes()
        result=preflight.inspect(f)
        self.assertFalse(result["ready"])
        self.assertIn("另存",result["checks"][-1]["detail"])
        self.assertEqual(before,f.read_bytes())

    def test_invalid_rules_and_reserved_name(self):
        f=self.root/"rules.json"
        f.write_text('{"threeW":1}',encoding="utf8")
        self.assertFalse(preflight.inspect(rules=f)["ready"])
        self.assertFalse(preflight.inspect(rename=["PROBE_IN","3V3"])["ready"])

    def test_wrong_ioc(self):
        f=self.root/"bad.ioc"
        f.write_text("Mcu.Name=Other\nMcu.Package=QFN\n",encoding="utf8")
        self.assertFalse(preflight.inspect(BOARD,ioc=f)["ready"])

    def test_picker_accepts_only_known_file_kind(self):
        with patch.object(file_picker.subprocess,"run") as run:
            with self.assertRaises(ValueError):
                file_picker.pick("unsupported")
            run.assert_not_called()
            run.return_value.returncode=0
            run.return_value.stdout=json.dumps(str(BOARD))
            self.assertEqual(file_picker.pick("file"),str(BOARD))
            with self.assertRaises(ValueError):
                file_picker.pick("ioc")
            run.return_value.stdout='""'
            self.assertEqual(file_picker.pick("file"),"")


class Delivery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.job=self.root/"CP-20261226-105913-abc123_x"
        self.p=self.job/"route-1/Copy/Board.eprj3"
        self.p.parent.mkdir(parents=True)
        self.p.write_text("{}",encoding="utf8")
        (self.p.parent/"private.txt").write_text("skip",encoding="utf8")
        self.report=dict(directory=str(self.job),status="review",geometryVerified=True,
                         project=str(self.p),netlistVerified=True,source="Board.eprj3",originalUnchanged=True)
        design.store(self.job/"report.json",self.report)
        studio.seal(self.job,self.report)

    def test_portable_zip_and_exclusions(self):
        with zipfile.ZipFile(io.BytesIO(studio.bundle(self.job))) as z:
            self.assertIsNone(z.testzip())
            self.assertFalse(any("private" in name for name in z.namelist()))
            r=json.loads(z.read("ChipPilot/report.json"))
            self.assertEqual(r["directory"],".")
            self.assertIn("ChipPilot/"+r["project"],z.namelist())
            z.extractall(self.root/"transfer")
        studio.verify(self.root/"transfer/ChipPilot")

    def test_changed_copper_stops_export(self):
        self.p.write_text("different",encoding="utf8")
        with self.assertRaisesRegex(ValueError,"变化"):
            studio.bundle(self.job)

    def test_new_or_missing_file_stops_export(self):
        self.p.unlink()
        with self.assertRaises(ValueError):
            studio.bundle(self.job)

    def test_path_limits_and_local_history(self):
        self.assertEqual(studio.history(self.root)[0]["id"],self.job.name)
        for k in ("../x","other","CP-20261226-105913-ab/123_x"):
            with self.assertRaises(ValueError):
                studio.resolve_job(self.root,k)
        with self.assertRaises(ValueError):
            studio.files(self.job,dict(self.report,project="../Copy/a.eprj3"))

    def test_embedded_html_is_inert_and_offline(self):
        rendered=studio.page([{"name":"</script><script>unsafe</script>"}])
        self.assertNotIn("<script>unsafe",rendered)
        self.assertIn('"token":null',rendered)

    def test_portable_examples_current(self):
        base=ROOT/"examples/studio"
        samples=studio.load(base/"boards.json")
        self.assertEqual(studio.page(samples),(base/"index.html").read_text(encoding="utf8"))
        self.assertEqual(len(samples),10)
        self.assertEqual([len(b["stats"]) for b in samples],[22,22,10,10,10,10,10,10,22,22])
        for board in samples[7:9]:
            self.assertTrue(board["netlistVerified"])
            self.assertEqual(board["aiRouting"]["source"],"replay")
            self.assertFalse(board["unrouted"] or board["drc"])
            self.assertEqual(board["screen"]["routing"]["topSignalPercent"],100)
        self.assertEqual(samples[7]["aiRouting"]["selected"],"ai")
        self.assertLess(samples[7]["length"],samples[2]["length"])
        self.assertEqual(len(samples[7]["vias"]),len(samples[2]["vias"]))

    def test_local_endpoints_require_session_token(self):
        server,state=live.create_server(0,token="local-tests")
        thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":0.05},daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        addr="http://127.0.0.1:%d"%server.server_address[1]
        for path,body in [("/api/studio/history",None),("/api/design/preflight",b"{}"),("/api/design/pick/file",b"")]:
            with self.assertRaises(error.HTTPError) as err:
                request.urlopen(request.Request(addr+path,data=body),timeout=5)
            self.assertEqual(err.exception.code,403)
            err.exception.close()
        headers={"X-ChipPilot-Token":state.token}
        with patch.object(design,"DEFAULT_OUT",self.root),patch.object(file_picker,"pick",return_value=""):
            for path,body in [("/api/studio/history",None),("/api/studio/bundle/"+self.job.name,None),
                              ("/api/design/preflight",b'{"route":true}'),("/api/design/pick/file",b"")]:
                with request.urlopen(request.Request(addr+path,data=body,headers=headers),timeout=5) as resp:
                    self.assertEqual(resp.status,200)
                    self.assertTrue(resp.read())

