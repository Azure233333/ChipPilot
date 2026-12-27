"""Test double for the ChipPilot v0.3 serial link.

Runs the same tiny ASCII protocol as firmware/src/cp_link.c over a local TCP
socket.  pyserial's `socket://127.0.0.1:PORT` transport connects to it, which
lets tests exercise the real host serial code without a board.

It is a simulator, never a substitute for a real F103:
  python tests/fake_device.py --tcp-port 9401 --input PB1 --route 2-3
"""
from __future__ import annotations

import argparse
import socketserver
import threading
import time
from collections import deque
from dataclasses import dataclass, field

ROUTE_COUNTS = {
    "1-2": (6, 0),
    "2-3": (0, 6),
    "open": (0, 0),
    "both": (6, 6),
    "uncertain": (3, 3),
}


@dataclass
class FakeChipPilotDevice:
    input_pin: str = "PB1"          # compile-time CP_IN pin: PB1 or PA7
    route: str = "2-3"              # what the "physical" JP1 scan should observe
    firmware: str = "0.3"
    mcu: str = "STM32F103C8T6"
    name: str = "ChipPilot-F103-R1"
    uid: str = "A1B2C3D4E5F6"
    result_override: str | None = None  # optional: force the loopback result
    measure_delay: float = 0.12
    state: str = "IDLE"
    checks: int = 0
    finish_at: float = 0.0
    pending_result: str = "CP_PASS"
    record_commands: bool = True
    commands: deque = field(default_factory=deque)

    def default_result(self) -> tuple[str, int]:
        expected = "1-2" if self.input_pin == "PB1" else "2-3"
        if self.route == expected:
            return "CP_PASS", 10
        return "CP_HIGH_MISMATCH", 2

    def _advance(self) -> None:
        if self.state == "RUNNING" and time.monotonic() >= self.finish_at:
            self.state = self.pending_result
            self.checks = {"CP_PASS": 10, "CP_LOW_MISMATCH": 1}.get(self.pending_result, 2)

    def command(self, line: str) -> str | None:
        text = str(line).strip()
        if not text:
            return None
        if self.record_commands:
            self.commands.append(text)
        if text == "CP:PING":
            return "CP:PONG,OK=1"
        if text == "CP:INFO":
            return ("CP:INFO,PROTO=1,FW=%s,DEV=%s,MCU=%s,IN=%s,UID=%s" %
                    (self.firmware, self.name, self.mcu, self.input_pin, self.uid))
        if text == "CP:SCAN":
            if self.state == "RUNNING":
                return "CP:ERR,CODE=BUSY"
            pb1, pa7 = ROUTE_COUNTS.get(self.route, (3, 3))
            self.state = "IDLE"
            self.checks = 0
            return "CP:SCAN,ROUTE=%s,PB1_HIGH=%d,PA7_HIGH=%d,ROUNDS=6" % (self.route, pb1, pa7)
        if text == "CP:START":
            if self.state == "RUNNING":
                return "CP:ERR,CODE=BUSY"
            self.state = "RUNNING"
            self.checks = 0
            result = self.result_override or self.default_result()[0]
            self.pending_result = result
            self.finish_at = time.monotonic() + self.measure_delay
            return "CP:START,OK=1"
        if text == "CP:STATUS":
            self._advance()
            return "CP:STATUS,RESULT=%s,CHECKS=%d" % (self.state, self.checks)
        return "CP:ERR,CODE=UNKNOWN"


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        while True:
            line = self.rfile.readline(512)
            if not line:
                return
            reply = self.server.device.command(line.decode("ascii", "replace").strip())
            if reply is not None:
                self.wfile.write((reply + "\r\n").encode("ascii"))
                self.wfile.flush()


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class FakeDeviceServer:
    def __init__(self, device: FakeChipPilotDevice | None = None, tcp_port: int = 0):
        self.device = device or FakeChipPilotDevice()
        self.server = _Server(("127.0.0.1", tcp_port), _Handler)
        self.server.device = self.device
        self.port = self.server.server_address[1]
        self.thread = None

    @property
    def url(self) -> str:
        return "socket://127.0.0.1:%d" % self.port

    def start(self) -> "FakeDeviceServer":
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        return self

    def stop(self) -> None:
        try:
            self.server.shutdown()
        except Exception:
            pass
        try:
            self.server.server_close()
        except Exception:
            pass

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="ChipPilot v0.3 模拟串口设备（测试/演示，不是实物）")
    parser.add_argument("--tcp-port", type=int, default=9401)
    parser.add_argument("--input", choices=["PB1", "PA7"], default="PB1")
    parser.add_argument("--route", choices=list(ROUTE_COUNTS), default="2-3")
    parser.add_argument("--result", choices=["auto", "CP_PASS", "CP_HIGH_MISMATCH", "CP_LOW_MISMATCH"], default="auto")
    parser.add_argument("--delay", type=float, default=0.25)
    args = parser.parse_args()
    device = FakeChipPilotDevice(input_pin=args.input, route=args.route, measure_delay=args.delay,
                                 result_override=None if args.result == "auto" else args.result)
    server = FakeDeviceServer(device, tcp_port=args.tcp_port)
    print("Fake ChipPilot device: %s — input=%s, route=%s (simulator, not hardware)" %
          (server.url, args.input, args.route), flush=True)
    try:
        server.server.serve_forever(poll_interval=0.1)
    except KeyboardInterrupt:
        pass
    finally:
        server.server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
