import json
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

from chippilot import live
from tests.fake_device import FakeChipPilotDevice, FakeDeviceServer


class LiveBridgeTests(unittest.TestCase):
    def test_local_origin_and_pinned_port(self):
        for headers in ({"Host": "untrusted.invalid"}, {"Origin": "http://untrusted.invalid"}):
            with self.assertRaises(urllib.error.HTTPError) as err:
                self.get("/", headers)
            self.assertEqual(err.exception.code, 403)
        for body in ({"port": "COM99"}, {"all_ports": True}, {"port": None}):
            with self.assertRaises(urllib.error.HTTPError) as err:
                self.post("/api/hardware/measure", body)
            self.assertEqual(err.exception.code, 400)
        self.assertFalse(self.fake.commands)
        with self.assertRaises(ValueError):
            live.create_server(0, host="0.0.0.0")

    def test_simulation_marked_without_flag(self):
        self.assertTrue(self.state.simulated)
        self.assertIn('"simulated": true', self.state.bootstrap_script())
        self.assertTrue(self.json_post("/api/hardware/detect")["result"]["simulated"])

    def setUp(self):
        self.fake = FakeChipPilotDevice(input_pin="PB1", route="2-3", measure_delay=0.08)
        self.fake_server = FakeDeviceServer(self.fake).start()
        self.addCleanup(self.fake_server.stop)
        self.server, self.state = live.create_server(0, serial_port=self.fake_server.url, token="test-token")
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)
        self.base = "http://127.0.0.1:%d" % self.server.server_address[1]

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()

    def get(self, path, headers=None):
        req = urllib.request.Request(self.base + path, headers=headers or {})
        return urllib.request.urlopen(req, timeout=10)

    def post(self, path, body=None, token="test-token", raw=None, content_type="application/json"):
        data = raw if raw is not None else json.dumps(body if body is not None else {}).encode("utf-8")
        headers = {"Content-Type": content_type}
        if token is not None:
            headers["X-ChipPilot-Token"] = token
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method="POST")
        return urllib.request.urlopen(req, timeout=20)

    def json_post(self, path, body=None, token="test-token"):
        response = self.post(path, body, token=token)
        return json.loads(response.read().decode("utf-8"))

    def test_design_requires_token_and_valid_local_paths(self):
        with mock.patch.object(live.design, "build") as build:
            for body, token, code in [({"route":True}, None, 403), ({"route":"yes"}, "test-token", 400),
                    ({"route":True,"source":"//server/test.net"}, "test-token", 400),
                    ({"route":True,"rules":"//server/board.json"}, "test-token", 400),
                    ({"route":True,"rules":"test.txt"}, "test-token", 400),
                    ({"route":False,"ioc":"wrong.txt"}, "test-token", 400)]:
                with self.assertRaises(urllib.error.HTTPError) as err:
                    self.json_post("/api/design/build", body, token=token)
                self.assertEqual(err.exception.code, code)
            build.assert_not_called()
            build.return_value = {"status":"review"}
            entry = "examples/reconcile/rerouted.net"
            ioc = "examples/reconcile/firmware/Loopback.ioc"
            ans = self.json_post("/api/design/build", {"source":entry,"route":False,"ioc":ioc})
            self.assertTrue(ans["ok"])
            self.assertEqual(build.call_args.args[0], live.ROOT / entry)
            self.assertEqual(build.call_args.kwargs["ioc"], live.ROOT / ioc)
            self.assertFalse(build.call_args.kwargs["route"])
            self.json_post("/api/design/build", {"source":"","route":True,"rules":"config/routing.json"})
            self.assertEqual(build.call_args.kwargs["rules"], live.ROOT/"config/routing.json")
            self.assertFalse(self.fake.commands)

    def test_index_injects_live_bootstrap_and_token(self):
        page = self.get("/").read().decode("utf-8")
        self.assertIn("window.__CHIP_LIVE__", page)
        self.assertIn("test-token", page)
        self.assertIn('<script type="application/json" id="cp-data">', page)
        self.assertIn("connect-src 'self'", page)
        # The page still loads its static, offline-capable data block after the injected token.
        self.assertIn("ChipPilotChatCore", page)
        self.assertIn("hw-detect", page)
        self.assertNotIn("</script></body></html>", page[: page.find("cp-data")])

    def test_health_is_public_and_reports_version(self):
        health = json.loads(self.get("/api/health").read().decode("utf-8"))
        self.assertTrue(health["ok"])
        self.assertTrue(health["live"])
        self.assertEqual(health["version"], "0.5")
        self.assertEqual(health["app"], "chippilot")

    def test_api_requires_token(self):
        for token in (None, "", "wrong-token"):
            for path in ("/api/hardware/detect", "/api/hardware/measure"):
                with self.subTest(token=token, path=path):
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        self.post(path, {}, token=token)
                    self.assertEqual(ctx.exception.code, 403)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.get("/api/hardware/last")
        self.assertEqual(ctx.exception.code, 403)

    def test_detect_endpoint_scans_real_jp1_and_returns_device(self):
        payload = self.json_post("/api/hardware/detect")
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["action"], "detect")
        result = payload["result"]
        self.assertTrue(result["found"])
        self.assertEqual(result["device"]["name"], "ChipPilot-F103-R1")
        self.assertEqual(result["device"]["input"], "PB1")
        self.assertEqual(result["scan"]["route"], "2-3")
        self.assertEqual((result["scan"]["pb1High"], result["scan"]["pa7High"]), (0, 6))
        self.assertIsNone(result["measured"])
        self.assertEqual(self.state.last_action, "detect")
        self.assertTrue(self.state.last_result["found"])
        self.assertIn("CP:INFO", self.fake.commands)
        self.assertIn("CP:SCAN", self.fake.commands)

    def test_measure_endpoint_reads_real_loopback_result(self):
        payload = self.json_post("/api/hardware/measure")
        result = payload["result"]
        self.assertTrue(payload["ok"])
        self.assertTrue(result["found"])
        self.assertEqual(result["scan"]["route"], "2-3")
        self.assertEqual(result["device"]["input"], "PB1")
        self.assertEqual(result["measured"]["result"], "CP_HIGH_MISMATCH")
        self.assertEqual(result["measured"]["checks"], 2)
        self.assertEqual(result["status"]["result"], "CP_HIGH_MISMATCH")
        self.assertEqual(self.state.last_action, "measure")

    def test_body_port_overrides_server_serial_port(self):
        server, state = live.create_server(0, serial_port=None, token="t2")
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = "http://127.0.0.1:%d" % server.server_address[1]
        req = urllib.request.Request(base + "/api/hardware/detect", data=json.dumps({"port": self.fake_server.url}).encode(),
                                     headers={"Content-Type": "application/json", "X-ChipPilot-Token": "t2"}, method="POST")
        result = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))["result"]
        self.assertTrue(result["found"])
        self.assertEqual(result["scan"]["route"], "2-3")

    def test_invalid_json_and_unknown_routes(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post("/api/hardware/detect", raw=b"{not-json")
        self.assertEqual(ctx.exception.code, 400)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.get("/no-such-page")
        self.assertEqual(ctx.exception.code, 404)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post("/api/other", {})
        self.assertEqual(ctx.exception.code, 404)

    def test_last_endpoint_returns_the_cached_result(self):
        self.json_post("/api/hardware/detect")
        last = json.loads(self.get("/api/hardware/last", {"X-ChipPilot-Token": "test-token"}).read().decode("utf-8"))
        self.assertTrue(last["ok"])
        self.assertEqual(last["action"], "detect")
        self.assertTrue(last["result"]["found"])
        self.assertEqual(last["result"]["scan"]["route"], "2-3")

    def test_no_device_result_is_reported_not_fabricated(self):
        # Stop the simulator, then point the bridge at its now-closed socket URL.
        self.fake_server.stop()
        server, state = live.create_server(0, serial_port=self.fake_server.url, token="tok")
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = "http://127.0.0.1:%d" % server.server_address[1]
        req = urllib.request.Request(base + "/api/hardware/detect", data=b"{}",
                                     headers={"Content-Type": "application/json", "X-ChipPilot-Token": "tok"}, method="POST")
        payload = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
        self.assertTrue(payload["ok"])
        self.assertFalse(payload["result"]["found"])
        self.assertIsNone(payload["result"]["device"])
        self.assertIsNone(payload["result"]["measured"])
        self.assertIn("没有找到响应 ChipPilot", payload["result"]["message"])

    def test_hardware_diagnose_endpoint_is_read_only_and_explains_stlink(self):
        reg = [{"vid": "0483", "pid": "3748", "instance": "7&x", "FriendlyName": "STM32 STLink",
                "DeviceDesc": "STLink dongle", "Service": "WinUSB"}]
        bt = [{"port": "COM4", "kind": "bluetooth", "description": "蓝牙链接上的标准串行 (COM4)",
               "hwid": "BTHENUM\\x", "name": "COM4", "vid": None, "pid": None}]
        with mock.patch("chippilot.hardware.list_serial_ports", return_value=bt), \
             mock.patch("chippilot.hardware._registry_usb_devices", return_value=reg):
            req = urllib.request.Request(
                self.base + "/api/hardware/diagnose", data=b"{}",
                headers={"Content-Type": "application/json", "X-ChipPilot-Token": "test-token"},
                method="POST")
            payload = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["action"], "diagnose")
        result = payload["result"]
        self.assertEqual(result["code"], "stlink-no-serial")
        self.assertEqual(result["probes"][0]["kind"], "stlink")
        self.assertIn("USB-TTL", result["message"])
        self.assertEqual(result["ports"], bt)
        # Diagnosis is read-only: it must not overwrite the last detection result/action.
        self.assertIsNone(self.state.last_action)

    def test_simulated_flag_is_explicit_in_result(self):
        server, state = live.create_server(0, serial_port=self.fake_server.url, token="sim", simulated=True)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = "http://127.0.0.1:%d" % server.server_address[1]
        req = urllib.request.Request(base + "/api/hardware/detect", data=b"{}",
                                     headers={"Content-Type": "application/json", "X-ChipPilot-Token": "sim"},
                                     method="POST")
        result = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))["result"]
        self.assertTrue(result["found"])
        self.assertIs(result["simulated"], True)


if __name__ == "__main__":
    unittest.main()
