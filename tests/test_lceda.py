import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from chippilot import lceda
from chippilot import live


class LcedaDriverTests(unittest.TestCase):
    def setUp(self):
        lceda._STATUS_CACHE.update({"key": None, "at": 0.0, "value": None})

    def test_version_parsing_and_cli_lookup(self):
        self.assertEqual(lceda.parse_version("JLCEDA Pro 4.1.128.eafc08c8\nUsage: ..."), {
            "product": "JLCEDA Pro", "version": "4.1.128.eafc08c8"})
        self.assertEqual(lceda.parse_version("EasyEDA Pro 4.2.0-rc1\n"), {
            "product": "EasyEDA Pro", "version": "4.2.0-rc1"})
        self.assertEqual(lceda.parse_version("no version here"), {"product": "", "version": ""})
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        exe = Path(tmp.name) / "lceda-pro.exe"
        exe.write_bytes(b"fake")
        self.assertEqual(lceda.find_cli(str(exe)), str(exe))
        with mock.patch.dict("os.environ", {"CHIPPILOT_LCEDA_EXE": str(exe)}, clear=False):
            self.assertEqual(lceda.find_cli(), str(exe))
        with mock.patch("chippilot.lceda._candidate_paths", return_value=[]):
            with self.assertRaises(lceda.LcedaError) as ctx:
                lceda.find_cli()
        self.assertIn("CHIPPILOT_LCEDA_EXE", str(ctx.exception))

    def test_status_reads_version_bridge_sessions_and_caches(self):
        with mock.patch("chippilot.lceda.find_cli", return_value=r"D:\lceda-pro\lceda-pro.exe"), \
             mock.patch("chippilot.lceda.help_text", return_value="JLCEDA Pro 4.1.128.eafc08c8\nUsage:"), \
             mock.patch("chippilot.lceda.doctor", return_value={"connected": True, "bridgeVersion": "4.1.128.eafc08c8"}), \
             mock.patch("chippilot.lceda.sessions", return_value=[{"sessionId": "s1", "status": "closed"}]):
            first = lceda.status(force=True)
            second = lceda.status(force=False)
        self.assertTrue(first["found"])
        self.assertEqual(first["driver"], "chippilot.lceda")
        self.assertEqual(first["version"], "4.1.128.eafc08c8")
        self.assertTrue(first["bridgeConnected"])
        self.assertEqual(first["sessions"][0]["sessionId"], "s1")
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])
        with mock.patch("chippilot.lceda.find_cli", side_effect=lceda.LcedaError("no client")):
            missing = lceda.status(force=True)
        self.assertFalse(missing["found"])
        self.assertIn("no client", missing["error"])
        self.assertEqual(missing["driver"], "chippilot.lceda")

    def test_extract_project_retries_ready_and_always_closes_session(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        project = Path(tmp.name) / "Board.eprj2"
        project.write_bytes(b"not-a-real-project")
        calls = []
        invoke_count = {"n": 0}

        def fake_run(args, timeout=90, exe=None):
            calls.append(list(args))
            if args[0] == "open":
                return {"sessionId": "sess-1"}
            if args[0] == "invoke":
                invoke_count["n"] += 1
                if invoke_count["n"] == 1:
                    raise lceda.LcedaError("LCEDA 工程在 30 秒内未就绪")
                return {"title": "Demo", "boards": [{"board": "B"}]}
            if args[0] == "session":
                return {"status": "closed"}
            raise AssertionError(args)

        with mock.patch("chippilot.lceda.find_cli", return_value="C:/fake/lceda-pro.exe"), \
             mock.patch("chippilot.lceda.run", side_effect=fake_run), \
             mock.patch("chippilot.lceda.time.sleep", return_value=None):
            value = lceda.extract_project(project)
        self.assertEqual(value["title"], "Demo")
        self.assertEqual(calls[0][0], "open")
        self.assertIn("--headless", calls[0])
        self.assertIn("true", calls[0])
        self.assertEqual(calls[-1][:2], ["session", "close"])
        self.assertIn("--destroy", calls[-1])
        self.assertEqual(invoke_count["n"], 2)

        # Non-retryable invoke error still closes the session and re-raises.
        calls.clear()

        def failing_run(args, timeout=90, exe=None):
            calls.append(list(args))
            if args[0] == "open":
                return {"sessionId": "sess-2"}
            if args[0] == "invoke":
                raise lceda.LcedaError("boom")
            return {"status": "closed"}

        with mock.patch("chippilot.lceda.find_cli", return_value="C:/fake/lceda-pro.exe"), \
             mock.patch("chippilot.lceda.run", side_effect=failing_run):
            with self.assertRaises(lceda.LcedaError):
                lceda.extract_project(project)
        self.assertEqual([c[0] for c in calls], ["open", "invoke", "session"])
        self.assertIn("--destroy", calls[-1])

    def test_status_cli_json(self):
        fake = {"found": True, "driver": "chippilot.lceda", "product": "JLCEDA Pro",
                "version": "4.1.128", "path": "D:/lceda-pro/lceda-pro.exe", "sessions": []}
        buf = io.StringIO()
        with mock.patch("chippilot.lceda.status", return_value=fake):
            with redirect_stdout(buf):
                rc = lceda.main(["--json", "status"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertTrue(payload["found"])
        self.assertEqual(payload["driver"], "chippilot.lceda")


class LcedaLiveEndpointTests(unittest.TestCase):
    TOKEN = "lceda-test-token"

    def test_lceda_status_endpoint_token_and_result(self):
        server, state = live.create_server(0, token=self.TOKEN)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.03}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = "http://127.0.0.1:%d" % server.server_address[1]
        fake = {"found": True, "driver": "chippilot.lceda", "embedded": True,
                "product": "JLCEDA Pro", "version": "4.1.128", "bridgeConnected": True,
                "path": "D:/lceda-pro/lceda-pro.exe", "sessions": []}

        def post(token):
            headers = {"Content-Type": "application/json"}
            if token is not None:
                headers["X-ChipPilot-Token"] = token
            req = urllib.request.Request(base + "/api/lceda/status", data=b'{"refresh":true}',
                                         headers=headers, method="POST")
            return urllib.request.urlopen(req, timeout=20)

        with mock.patch("chippilot.live.lceda.status", return_value=fake) as m:
            result = json.loads(post(self.TOKEN).read().decode("utf-8"))
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["version"], "4.1.128")
        self.assertEqual(m.call_args.kwargs.get("force"), True)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            post(None)
        self.assertEqual(ctx.exception.code, 403)


if __name__ == "__main__":
    unittest.main()
