import json
import os
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from chippilot import ai, live


class MockAIHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _write(self, status, raw: bytes):
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _write_sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

        def emit(payload):
            self.wfile.write(("data: " + json.dumps(payload, ensure_ascii=False) + "\n\n").encode("utf-8"))
            self.wfile.flush()
            interval = getattr(self.server, "stream_interval", 0.0)
            if interval:
                time.sleep(interval)

        try:
            reasoning = list(getattr(self.server, "stream_reasoning", []) or [])
            chunks = list(getattr(self.server, "stream_chunks", []) or [])
            error_after = getattr(self.server, "stream_error_after", None)
            for piece in reasoning:
                emit({"id": "mock-stream", "model": self.server.model,
                      "choices": [{"index": 0, "delta": {"reasoning_content": piece}, "finish_reason": None}]})
            for index, piece in enumerate(chunks):
                emit({"id": "mock-stream", "model": self.server.model,
                      "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}]})
                if error_after is not None and index + 1 >= error_after:
                    emit({"error": {"message": getattr(self.server, "stream_error_message", "mock stream failure")}})
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                    return
            emit({"id": "mock-stream", "model": self.server.model,
                  "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            body = None
        self.server.requests.append({
            "path": self.path,
            "headers": {k.lower(): v for k, v in self.headers.items()},
            "body": body,
        })
        mode = self.server.mode
        if mode == "sleep":
            time.sleep(self.server.delay)
            mode = "ok"
        if mode == "raw":
            self._write(self.server.status, self.server.raw_body)
            return
        if mode == "status":
            payload = {"error": {"message": self.server.error_message}}
            self._write(self.server.status, json.dumps(payload).encode("utf-8"))
            return
        if body and body.get("stream") and getattr(self.server, "stream_mode", "sse") == "sse":
            self._write_sse()
            return
        content = self.server.reply
        payload = {
            "id": "mock-chatcmpl-1",
            "model": self.server.model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
        }
        self._write(200, json.dumps(payload).encode("utf-8"))


class MockAIServer:
    def __init__(self, reply="这是模拟 AI 的补充解释。", model="mock-model"):
        self.reply = reply
        self.model = model
        self.requests = []
        self.mode = "ok"
        self.status = 500
        self.error_message = "mock upstream error"
        self.delay = 0.01
        self.raw_body = b"not-json"
        self.stream_mode = "sse"
        self.stream_chunks = None
        self.stream_reasoning = []
        self.stream_interval = 0.0
        self.stream_error_after = None
        self.stream_error_message = "mock stream failure"
        self.httpd = None
        self.thread = None

    def start(self):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), MockAIHandler)
        self.httpd.requests = self.requests
        self.httpd.reply = self.reply
        self.httpd.model = self.model
        self.httpd.mode = "ok"
        self.httpd.status = self.status
        self.httpd.error_message = self.error_message
        self.httpd.delay = self.delay
        self.httpd.raw_body = self.raw_body
        self.httpd.stream_mode = self.stream_mode
        self.httpd.stream_chunks = list(self.stream_chunks) if self.stream_chunks is not None else ["这是模拟 ", "流式 ", "回复。"]
        self.httpd.stream_reasoning = list(self.stream_reasoning)
        self.httpd.stream_interval = self.stream_interval
        self.httpd.stream_error_after = self.stream_error_after
        self.httpd.stream_error_message = self.stream_error_message
        self.thread = threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.thread.start()
        return self

    @property
    def base_url(self):
        return "http://127.0.0.1:%d/v1" % self.httpd.server_address[1]

    def set(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self.httpd, key, value)

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()


def parse_sse(raw: bytes):
    events = []
    text = raw.decode("utf-8", errors="replace")
    for part in text.replace("\r\n", "\n").split("\n\n"):
        data_lines = [line[5:].lstrip() for line in part.split("\n") if line.startswith("data:")]
        if not data_lines:
            continue
        data = "\n".join(data_lines).strip()
        if not data or data == "[DONE]":
            continue
        try:
            events.append(json.loads(data))
        except Exception:
            pass
    return events


def config_for(server, **kwargs):
    options = dict(provider="compatible", model="mock-model", base_url=server.base_url,
                   label="Mock AI", api_key="sk-test-secret-1234567890", timeout=2.0)
    options.update(kwargs)
    return ai.AIConfig(**options)


class AIConfigTests(unittest.TestCase):
    def test_no_opt_in_returns_none(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(ai.resolve_config())

    def test_deepseek_defaults_and_secret_is_not_public(self):
        with mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": "sk-test-123456789"}, clear=True):
            cfg = ai.resolve_config(provider="deepseek")
        self.assertEqual(cfg.provider, "deepseek")
        self.assertEqual(cfg.label, "DeepSeek")
        self.assertEqual(cfg.model, "deepseek-chat")
        self.assertEqual(cfg.base_url, "https://api.deepseek.com/v1")
        self.assertEqual(cfg.api_key, "sk-test-123456789")
        public = cfg.public()
        self.assertEqual(public, {"enabled": True, "provider": "deepseek", "label": "DeepSeek", "model": "deepseek-chat"})
        self.assertNotIn("api_key", public)
        self.assertNotIn("sk-test", repr(cfg))
        self.assertNotIn("base_url", public)

    def test_openai_requires_key_and_uses_env(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ai.AIConfigError) as ctx:
                ai.resolve_config(provider="openai")
            self.assertIn("OPENAI_API_KEY", str(ctx.exception))
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-openai-test-0000"}, clear=True):
            cfg = ai.resolve_config(provider="openai")
        self.assertEqual(cfg.model, "gpt-4o-mini")
        self.assertEqual(cfg.base_url, "https://api.openai.com/v1")

    def test_ollama_needs_no_key_and_accepts_overrides(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            cfg = ai.resolve_config(provider="ollama")
        self.assertEqual(cfg.base_url, "http://127.0.0.1:11434/v1")
        self.assertEqual(cfg.model, "qwen2.5:7b")
        self.assertEqual(cfg.api_key, "")
        with mock.patch.dict(os.environ, {}, clear=True):
            cfg = ai.resolve_config(provider="ollama", model="llama3.1:8b", base_url="http://127.0.0.1:9999/v1/")
        self.assertEqual(cfg.model, "llama3.1:8b")
        self.assertEqual(cfg.base_url, "http://127.0.0.1:9999/v1")

    def test_compatible_can_be_selected_by_env_or_flags(self):
        env = {"CHIPPILOT_AI_MODEL": "my-model", "CHIPPILOT_AI_BASE_URL": "https://api.example.test/v1"}
        with mock.patch.dict(os.environ, env, clear=True):
            cfg = ai.resolve_config()
        self.assertEqual(cfg.provider, "compatible")
        self.assertEqual(cfg.model, "my-model")
        self.assertEqual(cfg.base_url, "https://api.example.test/v1")
        self.assertEqual(cfg.api_key, "")
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ai.AIConfigError) as ctx:
                ai.resolve_config(provider="compatible")
            self.assertIn("--ai-base-url", str(ctx.exception))
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ai.AIConfigError) as ctx:
                ai.resolve_config(provider="compatible", base_url="https://api.example.test/v1")
            self.assertIn("--ai-model", str(ctx.exception))
        with mock.patch.dict(os.environ, {}, clear=True):
            cfg = ai.resolve_config(provider="compatible", base_url="https://api.example.test/v1/chat/completions",
                                    model="m1", timeout=12.0)
        self.assertEqual(cfg.base_url, "https://api.example.test/v1")
        self.assertEqual(cfg.timeout, 12.0)

    def test_env_provider_and_key_fallback(self):
        env = {
            "CHIPPILOT_AI_PROVIDER": "deepseek",
            "CHIPPILOT_AI_MODEL": "deepseek-reasoner",
            "CHIPPILOT_AI_BASE_URL": "https://api.deepseek.com/v1",
            "CHIPPILOT_AI_API_KEY": "sk-fallback-key-000",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            cfg = ai.resolve_config()
        self.assertEqual(cfg.model, "deepseek-reasoner")
        self.assertEqual(cfg.api_key, "sk-fallback-key-000")

    def test_invalid_config_is_rejected(self):
        bad_cases = [
            dict(provider="unknown"),
            dict(provider="ollama", base_url="ftp://example.test/v1"),
            dict(provider="ollama", base_url="http://user:pass@example.test/v1"),
            dict(provider="ollama", base_url="https://example.test/v1?x=1"),
            dict(provider="ollama", model="bad model"),
            dict(provider="ollama", timeout=0.2),
        ]
        for kwargs in bad_cases:
            with self.subTest(kwargs=kwargs):
                with mock.patch.dict(os.environ, {}, clear=True):
                    with self.assertRaises(ai.AIConfigError):
                        ai.resolve_config(**kwargs)


class AIRequestTests(unittest.TestCase):
    def test_build_messages_includes_context_history_and_guardrails(self):
        history = [
            {"role": "user", "content": "之前的问题"},
            {"role": "assistant", "content": "x" * 5000},
        ]
        msgs = ai.build_messages("现在怎么办？", context={
            "jp1": "2-3", "hardware": {"simulated": True},
            "mcuFocus": {"id": "esp32", "name": "ESP32", "core": "Xtensa LX6 双核"},
        },
                                 history=history)
        self.assertEqual(msgs[0]["role"], "system")
        self.assertIn("当前实验事实", msgs[0]["content"])
        self.assertIn('"simulated":true', msgs[0]["content"])
        self.assertIn("模拟设备", msgs[0]["content"])
        self.assertIn("不能执行操作", msgs[0]["content"])
        self.assertIn("通用软件/硬件问题", msgs[0]["content"])
        self.assertIn("ESP32", msgs[0]["content"])
        self.assertIn('"mcuFocus":{"id":"esp32"', msgs[0]["content"])
        self.assertEqual(msgs[1]["role"], "user")
        self.assertEqual(msgs[2]["role"], "assistant")
        self.assertEqual(len(msgs[2]["content"]), ai.MAX_HISTORY_CHARS)
        self.assertEqual(msgs[-1], {"role": "user", "content": "现在怎么办？"})
        # no tool/function calling is ever advertised
        self.assertNotIn("tools", json.dumps(msgs))

    def test_history_is_limited_to_last_items(self):
        history = [{"role": "user", "content": "q%d" % i} for i in range(20)]
        msgs = ai.build_messages("last", history=history)
        self.assertEqual(len(msgs), 1 + ai.MAX_HISTORY_ITEMS + 1)
        self.assertEqual(msgs[1]["content"], "q12")
        self.assertEqual(msgs[-2]["content"], "q19")

    def test_input_validation(self):
        cases = [
            (dict(message=""), ai.AIInputError),
            (dict(message="x" * (ai.MAX_MESSAGE_CHARS + 1)), ai.AIInputError),
            (dict(message=123), ai.AIInputError),
            (dict(message="hi", context=["not", "a", "dict"]), ai.AIInputError),
            (dict(message="hi", context={"x": "y" * (ai.MAX_CONTEXT_CHARS + 10)}), ai.AIInputError),
            (dict(message="hi", history="bad"), ai.AIInputError),
            (dict(message="hi", history=[{"role": "system", "content": "x"}]), ai.AIInputError),
            (dict(message="hi", history=[{"role": "user", "content": 1}]), ai.AIInputError),
        ]
        for kwargs, error_type in cases:
            with self.subTest(kwargs=str(kwargs)[:90]):
                with self.assertRaises(error_type):
                    ai.build_messages(**kwargs)

    def test_chat_calls_openai_compatible_endpoint(self):
        mock_server = MockAIServer(reply="根据当前状态，先核对 JP1 与固件。").start()
        self.addCleanup(mock_server.stop)
        cfg = config_for(mock_server)
        result = ai.chat(cfg, "为什么读不到？", context={"jp1": "2-3", "state": "CHANGE", "hardware": None},
                         history=[{"role": "user", "content": "你好"}])
        self.assertEqual(result["reply"], "根据当前状态，先核对 JP1 与固件。")
        self.assertEqual(result["model"], "mock-model")
        self.assertEqual(result["provider"], "compatible")
        self.assertEqual(result["label"], "Mock AI")
        self.assertEqual(len(mock_server.requests), 1)
        req = mock_server.requests[0]
        self.assertEqual(req["path"], "/v1/chat/completions")
        self.assertEqual(req["headers"].get("authorization"), "Bearer sk-test-secret-1234567890")
        body = req["body"]
        self.assertEqual(body["model"], "mock-model")
        self.assertFalse(body["stream"])
        self.assertEqual(body["messages"][-1], {"role": "user", "content": "为什么读不到？"})
        self.assertIn("当前实验事实", body["messages"][0]["content"])
        self.assertIn('"jp1":"2-3"', body["messages"][0]["content"])
        self.assertIn({"role": "user", "content": "你好"}, body["messages"])
        self.assertEqual(len(body["messages"]), 3)
        self.assertNotIn("sk-test-secret", json.dumps(body))

    def test_chat_accepts_content_parts_and_reports_actual_model(self):
        mock_server = MockAIServer(reply="reply").start()
        self.addCleanup(mock_server.stop)
        cfg = config_for(mock_server)
        # Replace content with an OpenAI-style parts list in the mock payload.
        mock_server.set(model="mock-model-2026")
        payload = {"choices": [{"message": {"content": [{"type": "text", "text": "part1 "}, {"type": "text", "text": "part2"}]}}],
                   "model": "mock-model-2026"}
        raw = json.dumps(payload).encode()
        mock_server.set(raw_body=raw, mode="raw", status=200)
        # "raw" mode writes raw_body as-is; a 200 raw JSON body must still parse.
        # MockAIHandler's raw mode cannot produce 200 via status? It can: status=200.
        result = ai.chat(cfg, "hi")
        self.assertEqual(result["reply"], "part1 part2")
        self.assertEqual(result["model"], "mock-model-2026")

    def test_upstream_errors_are_mapped_and_key_is_redacted(self):
        mock_server = MockAIServer().start()
        self.addCleanup(mock_server.stop)
        cfg = config_for(mock_server)
        for status, expected in [(401, "401"), (429, "429"), (500, "500")]:
            with self.subTest(status=status):
                mock_server.set(mode="status", status=status,
                                error_message="bad key sk-test-secret-1234567890 here")
                with self.assertRaises(ai.AICallError) as ctx:
                    ai.chat(cfg, "hi")
                message = str(ctx.exception)
                self.assertIn(expected, message)
                self.assertNotIn("sk-test-secret-1234567890", message)
                self.assertIn("***", message)
        self.assertEqual(mock_server.requests[-1]["headers"].get("authorization"),
                         "Bearer sk-test-secret-1234567890")

    def test_invalid_upstream_payloads_raise_readable_errors(self):
        mock_server = MockAIServer().start()
        self.addCleanup(mock_server.stop)
        cfg = config_for(mock_server)
        mock_server.set(mode="raw", raw_body=b"not json", status=200)
        with self.assertRaises(ai.AICallError) as ctx:
            ai.chat(cfg, "hi")
        self.assertIn("非 JSON", str(ctx.exception))
        for raw in (b"{}", b'{"choices":[]}', b'{"choices":[{"message":{"content":""}}]}'):
            mock_server.set(mode="raw", raw_body=raw, status=200)
            with self.subTest(raw=raw):
                with self.assertRaises(ai.AICallError):
                    ai.chat(cfg, "hi")

    def test_timeout_is_reported(self):
        mock_server = MockAIServer().start()
        self.addCleanup(mock_server.stop)
        cfg = config_for(mock_server, timeout=0.2)
        mock_server.set(mode="sleep", delay=0.8)
        started = time.monotonic()
        with self.assertRaises(ai.AICallError) as ctx:
            ai.chat(cfg, "hi")
        elapsed = time.monotonic() - started
        self.assertIn("没有回复", str(ctx.exception))
        self.assertLess(elapsed, 3.0)

    def test_chat_stream_yields_reasoning_deltas_and_done(self):
        mock_server = MockAIServer().start()
        self.addCleanup(mock_server.stop)
        mock_server.set(
            stream_chunks=["第一段。", "第二段。"],
            stream_reasoning=["先看 ", "JP1。"],
            model="mock-stream-model",
        )
        cfg = config_for(mock_server)
        events = list(ai.chat_stream(
            cfg, "为什么读不到？",
            context={"jp1": "2-3", "hardware": None},
            history=[{"role": "user", "content": "你好"}],
        ))
        self.assertEqual([e["type"] for e in events], ["reasoning", "reasoning", "delta", "delta", "done"])
        self.assertEqual("".join(e["text"] for e in events if e["type"] == "reasoning"), "先看 JP1。")
        self.assertEqual("".join(e["text"] for e in events if e["type"] == "delta"), "第一段。第二段。")
        self.assertEqual(events[-1]["reply"], "第一段。第二段。")
        self.assertEqual(events[-1]["model"], "mock-stream-model")
        self.assertTrue(events[-1]["streamed"])
        req = mock_server.requests[0]
        self.assertEqual(req["path"], "/v1/chat/completions")
        self.assertTrue(req["body"]["stream"])
        self.assertEqual(req["headers"].get("authorization"), "Bearer sk-test-secret-1234567890")
        self.assertEqual(req["headers"].get("accept"), "text/event-stream")
        self.assertEqual(req["body"]["messages"][-1], {"role": "user", "content": "为什么读不到？"})
        self.assertIn('"jp1":"2-3"', req["body"]["messages"][0]["content"])
        self.assertNotIn("sk-test-secret", json.dumps(events))

    def test_chat_stream_json_fallback_and_empty_stream_error(self):
        mock_server = MockAIServer().start()
        self.addCleanup(mock_server.stop)
        cfg = config_for(mock_server)
        mock_server.set(stream_mode="json", reply="整段 JSON 回复")
        events = list(ai.chat_stream(cfg, "hi"))
        self.assertEqual(events[0], {"type": "delta", "text": "整段 JSON 回复"})
        self.assertEqual(events[-1]["reply"], "整段 JSON 回复")
        self.assertFalse(events[-1]["streamed"])
        self.assertTrue(mock_server.requests[0]["body"]["stream"])
        # An SSE response with no answer content is a readable error, not an empty AI card.
        mock_server.set(stream_mode="sse", stream_chunks=[], stream_reasoning=[])
        with self.assertRaises(ai.AICallError) as ctx:
            list(ai.chat_stream(cfg, "hi"))
        self.assertIn("空回复", str(ctx.exception))

    def test_chat_stream_errors_redact_key(self):
        mock_server = MockAIServer().start()
        self.addCleanup(mock_server.stop)
        cfg = config_for(mock_server)
        mock_server.set(mode="status", status=401, error_message="bad sk-test-secret-1234567890")
        with self.assertRaises(ai.AICallError) as ctx:
            list(ai.chat_stream(cfg, "hi"))
        message = str(ctx.exception)
        self.assertIn("401", message)
        self.assertIn("***", message)
        self.assertNotIn("sk-test-secret-1234567890", message)
        # A provider error after some deltas surfaces as an error event; partial text may be kept.
        mock_server.set(mode="ok", stream_mode="sse", stream_chunks=["部分内容"],
                        stream_error_after=1, stream_error_message="mid sk-test-secret-1234567890 failed")
        partial = []
        with self.assertRaises(ai.AICallError) as ctx:
            for event in ai.chat_stream(cfg, "hi"):
                partial.append(event)
        self.assertEqual([e["text"] for e in partial if e["type"] == "delta"], ["部分内容"])
        self.assertIn("流式服务返回错误", str(ctx.exception))
        self.assertIn("***", str(ctx.exception))
        self.assertNotIn("sk-test-secret-1234567890", str(ctx.exception))


class LiveAIIntegrationTests(unittest.TestCase):
    TOKEN = "ai-test-token"

    def start_live(self, ai_config=None):
        server, state = live.create_server(0, token=self.TOKEN, ai_config=ai_config)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.03}, daemon=True)
        thread.start()

        def stop():
            server.shutdown()
            server.server_close()

        self.addCleanup(stop)
        return "http://127.0.0.1:%d" % server.server_address[1], state

    def get(self, url, headers=None):
        req = urllib.request.Request(url, headers=headers or {})
        return urllib.request.urlopen(req, timeout=10)

    def post(self, url, body, token="ai-test-token", raw=None):
        data = raw if raw is not None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if token is not None:
            headers["X-ChipPilot-Token"] = token
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        return urllib.request.urlopen(req, timeout=20)

    def test_without_ai_the_bridge_stays_rule_only(self):
        base, state = self.start_live()
        self.assertIsNone(state.ai_config)
        health = json.loads(self.get(base + "/api/health").read().decode())
        self.assertFalse(health["ai"]["enabled"])
        page = self.get(base + "/").read().decode("utf-8")
        self.assertIn('"ai": {"enabled": false}', page)
        self.assertNotIn("sk-test-secret-1234567890", page)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post(base + "/api/ai/chat", {"message": "你好"})
        self.assertEqual(ctx.exception.code, 503)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post(base + "/api/ai/chat", {"message": "你好"}, token=None)
        self.assertEqual(ctx.exception.code, 403)

    def test_page_injects_ai_status_but_no_secret(self):
        mock_server = MockAIServer().start()
        self.addCleanup(mock_server.stop)
        cfg = config_for(mock_server)
        base, state = self.start_live(cfg)
        page = self.get(base + "/").read().decode("utf-8")
        self.assertIn("window.__CHIP_LIVE__", page)
        self.assertIn('"enabled": true', page)
        self.assertIn('"model": "mock-model"', page)
        self.assertIn("Mock AI", page)
        self.assertNotIn("sk-test-secret-1234567890", page)
        self.assertNotIn("127.0.0.1:%d" % mock_server.httpd.server_address[1], page)
        health = json.loads(self.get(base + "/api/health").read().decode())
        self.assertTrue(health["ai"]["enabled"])
        self.assertEqual(health["ai"]["model"], "mock-model")

    def test_chat_proxy_returns_ai_reply_and_passes_context(self):
        mock_server = MockAIServer(reply="建议先核对跳帽，再到规则里确认。").start()
        self.addCleanup(mock_server.stop)
        cfg = config_for(mock_server)
        base, state = self.start_live(cfg)
        payload = {
            "message": "为什么读不到？",
            "context": {"jp1": "2-3", "firmware": "old", "state": "CHANGE", "hardware": None},
            "history": [{"role": "user", "content": "JP1 改到 2-3 了"}],
        }
        response = json.loads(self.post(base + "/api/ai/chat", payload).read().decode("utf-8"))
        self.assertTrue(response["ok"])
        self.assertEqual(response["result"]["reply"], "建议先核对跳帽，再到规则里确认。")
        self.assertEqual(response["result"]["provider"], "compatible")
        self.assertEqual(response["result"]["label"], "Mock AI")
        self.assertEqual(response["result"]["model"], "mock-model")
        req = mock_server.requests[0]
        self.assertEqual(req["path"], "/v1/chat/completions")
        self.assertEqual(req["headers"].get("authorization"), "Bearer sk-test-secret-1234567890")
        self.assertEqual(req["body"]["messages"][-1]["content"], "为什么读不到？")
        self.assertIn("当前实验事实", req["body"]["messages"][0]["content"])
        self.assertIn('"jp1":"2-3"', req["body"]["messages"][0]["content"])

    def test_ai_endpoint_requires_token_and_validates_input(self):
        mock_server = MockAIServer().start()
        self.addCleanup(mock_server.stop)
        cfg = config_for(mock_server)
        base, state = self.start_live(cfg)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post(base + "/api/ai/chat", {"message": "hi"}, token="wrong")
        self.assertEqual(ctx.exception.code, 403)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post(base + "/api/ai/chat", {"message": "hi"}, token=None)
        self.assertEqual(ctx.exception.code, 403)
        for body in [{}, {"message": 123}, {"message": "hi", "context": []}, {"message": "hi", "history": "bad"}]:
            with self.subTest(body=body):
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    self.post(base + "/api/ai/chat", body)
                self.assertEqual(ctx.exception.code, 400)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post(base + "/api/ai/chat", None, raw=b"{not-json")
        self.assertEqual(ctx.exception.code, 400)
        self.assertEqual(mock_server.requests, [])

    def test_upstream_failure_is_502_without_key(self):
        mock_server = MockAIServer().start()
        self.addCleanup(mock_server.stop)
        cfg = config_for(mock_server)
        base, state = self.start_live(cfg)
        mock_server.set(mode="status", status=401, error_message="bad sk-test-secret-1234567890")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post(base + "/api/ai/chat", {"message": "hi"})
        self.assertEqual(ctx.exception.code, 502)
        body = ctx.exception.read().decode("utf-8")
        self.assertIn("401", body)
        self.assertNotIn("sk-test-secret-1234567890", body)
        self.assertIn("***", body)

    def test_runtime_config_enables_ai_and_clear_disables_it(self):
        mock_server = MockAIServer(reply="页面输入 Key 后的 AI 回复。").start()
        self.addCleanup(mock_server.stop)
        base, state = self.start_live()
        self.assertIsNone(state.ai_config)
        payload = {
            "provider": "compatible",
            "model": "mock-model",
            "base_url": mock_server.base_url,
            "api_key": "sk-ui-test-1234567890",
        }
        response = json.loads(self.post(base + "/api/ai/config", payload).read().decode())
        self.assertTrue(response["ok"])
        self.assertEqual(response["result"], {"enabled": True, "provider": "compatible",
                                              "label": "OpenAI 兼容端点", "model": "mock-model"})
        self.assertNotIn("sk-ui-test", json.dumps(response))
        self.assertNotIn("127.0.0.1", json.dumps(response))
        self.assertEqual(state.ai_config.api_key, "sk-ui-test-1234567890")
        health = json.loads(self.get(base + "/api/health").read().decode())
        self.assertTrue(health["ai"]["enabled"])
        self.assertEqual(health["ai"]["provider"], "compatible")
        page = self.get(base + "/").read().decode("utf-8")
        self.assertIn('"enabled": true', page)
        self.assertIn('"model": "mock-model"', page)
        self.assertNotIn("sk-ui-test-1234567890", page)
        self.assertNotIn(mock_server.base_url, page)

        chat = json.loads(self.post(base + "/api/ai/chat", {"message": "你好"}).read().decode())
        self.assertTrue(chat["ok"])
        self.assertEqual(chat["result"]["reply"], "页面输入 Key 后的 AI 回复。")
        self.assertEqual(mock_server.requests[0]["headers"].get("authorization"),
                         "Bearer sk-ui-test-1234567890")

        cleared = json.loads(self.post(base + "/api/ai/clear", {}).read().decode())
        self.assertEqual(cleared, {"ok": True, "result": {"enabled": False}})
        self.assertIsNone(state.ai_config)
        health = json.loads(self.get(base + "/api/health").read().decode())
        self.assertFalse(health["ai"]["enabled"])
        page = self.get(base + "/").read().decode("utf-8")
        self.assertIn('"ai": {"enabled": false}', page)
        self.assertNotIn("sk-ui-test-1234567890", page)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post(base + "/api/ai/chat", {"message": "你好"})
        self.assertEqual(ctx.exception.code, 503)

    def test_runtime_config_requires_token_and_validates_input(self):
        base, state = self.start_live()
        valid = {"provider": "compatible", "model": "mock-model", "base_url": "https://example.test/v1"}
        for token in (None, "", "wrong-token"):
            with self.subTest(token=token):
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    self.post(base + "/api/ai/config", valid, token=token)
                self.assertEqual(ctx.exception.code, 403)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post(base + "/api/ai/clear", {}, token=None)
        self.assertEqual(ctx.exception.code, 403)
        bad_bodies = [
            {"provider": "unknown"},
            {"provider": "compatible"},
            {"provider": "compatible", "model": "m", "base_url": "ftp://example.test/v1"},
            {"provider": "compatible", "model": "m", "base_url": "https://example.test/v1", "api_key": 123},
            {"provider": ["deepseek"]},
        ]
        for body in bad_bodies:
            with self.subTest(body=body):
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    self.post(base + "/api/ai/config", body)
                self.assertEqual(ctx.exception.code, 400)
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self.post(base + "/api/ai/config", {"provider": "deepseek"})
        self.assertEqual(ctx.exception.code, 400)
        self.assertIn("DEEPSEEK_API_KEY", ctx.exception.read().decode("utf-8"))
        self.assertIsNone(state.ai_config)
        health = json.loads(self.get(base + "/api/health").read().decode())
        self.assertFalse(health["ai"]["enabled"])
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post(base + "/api/ai/config", {})
        self.assertEqual(ctx.exception.code, 400)

    def test_runtime_config_reuses_key_only_for_same_provider_and_endpoint(self):
        base, state = self.start_live()
        with mock.patch.dict(os.environ, {}, clear=True):
            first = json.loads(self.post(base + "/api/ai/config", {
                "provider": "deepseek", "model": "deepseek-chat", "api_key": "sk-dummy-key-123456",
            }).read().decode())
            self.assertTrue(first["ok"])
            self.assertEqual(state.ai_config.api_key, "sk-dummy-key-123456")
            self.assertEqual(state.ai_config.model, "deepseek-chat")
            self.assertNotIn("sk-dummy-key", json.dumps(first))
            second = json.loads(self.post(base + "/api/ai/config", {
                "provider": "deepseek", "model": "deepseek-reasoner",
            }).read().decode())
            self.assertTrue(second["ok"])
            self.assertEqual(state.ai_config.model, "deepseek-reasoner")
            self.assertEqual(state.ai_config.api_key, "sk-dummy-key-123456")
            self.assertNotIn("sk-dummy-key", json.dumps(second))
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self.post(base + "/api/ai/config", {"provider": "openai", "model": "gpt-4o-mini"})
            self.assertEqual(ctx.exception.code, 400)
            self.assertEqual(state.ai_config.provider, "deepseek")
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self.post(base + "/api/ai/config", {
                    "provider": "deepseek", "base_url": "https://proxy.example.test/v1",
                })
            self.assertEqual(ctx.exception.code, 400)
            self.assertEqual(state.ai_config.base_url, "https://api.deepseek.com/v1")
            self.assertEqual(state.ai_config.api_key, "sk-dummy-key-123456")
        health = json.loads(self.get(base + "/api/health").read().decode())
        self.assertEqual(health["ai"]["model"], "deepseek-reasoner")

    def test_stream_proxy_sends_sse_events_and_json_fallback(self):
        mock_server = MockAIServer().start()
        self.addCleanup(mock_server.stop)
        mock_server.set(
            stream_chunks=["流式一，", "流式二。"],
            stream_reasoning=["先想一下。"],
            model="mock-stream-model",
        )
        base, state = self.start_live(config_for(mock_server))
        response = self.post(base + "/api/ai/chat/stream", {
            "message": "为什么读不到？",
            "context": {"jp1": "2-3", "state": "CHANGE", "hardware": None},
            "history": [{"role": "user", "content": "你好"}],
        })
        self.assertIn("text/event-stream", response.headers.get("Content-Type", ""))
        events = parse_sse(response.read())
        self.assertEqual(events[0]["type"], "start")
        self.assertEqual(events[0]["model"], "mock-model")
        self.assertEqual([e["type"] for e in events], ["start", "reasoning", "delta", "delta", "done"])
        self.assertEqual(events[1]["text"], "先想一下。")
        self.assertEqual("".join(e["text"] for e in events if e["type"] == "delta"), "流式一，流式二。")
        self.assertEqual(events[-1]["reply"], "流式一，流式二。")
        self.assertEqual(events[-1]["model"], "mock-stream-model")
        self.assertEqual(events[-1]["provider"], "compatible")
        self.assertEqual(events[-1]["label"], "Mock AI")
        self.assertTrue(events[-1]["streamed"])
        self.assertNotIn("sk-test-secret", json.dumps(events))
        req = mock_server.requests[0]
        self.assertTrue(req["body"]["stream"])
        self.assertEqual(req["headers"].get("authorization"), "Bearer sk-test-secret-1234567890")
        self.assertIn('"jp1":"2-3"', req["body"]["messages"][0]["content"])
        self.assertEqual(req["body"]["messages"][-1], {"role": "user", "content": "为什么读不到？"})

        # Upstream that ignores stream:true and returns one JSON body still works over the SSE endpoint.
        mock_server.set(stream_mode="json", reply="整段 JSON 回退。")
        events = parse_sse(self.post(base + "/api/ai/chat/stream", {"message": "hi"}).read())
        self.assertEqual([e["type"] for e in events], ["start", "delta", "done"])
        self.assertEqual(events[1]["text"], "整段 JSON 回退。")
        self.assertEqual(events[-1]["reply"], "整段 JSON 回退。")
        self.assertFalse(events[-1]["streamed"])
        self.assertEqual(len(mock_server.requests), 2)

    def test_stream_proxy_requires_token_and_validates_input(self):
        mock_server = MockAIServer().start()
        self.addCleanup(mock_server.stop)
        base, state = self.start_live(config_for(mock_server))
        for token in (None, "wrong-token"):
            with self.subTest(token=token):
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    self.post(base + "/api/ai/chat/stream", {"message": "hi"}, token=token)
                self.assertEqual(ctx.exception.code, 403)
        for body in [{}, {"message": 123}, {"message": "hi", "context": []}, {"message": "hi", "history": "bad"}]:
            with self.subTest(body=body):
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    self.post(base + "/api/ai/chat/stream", body)
                self.assertEqual(ctx.exception.code, 400)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post(base + "/api/ai/chat/stream", None, raw=b"{not-json")
        self.assertEqual(ctx.exception.code, 400)
        self.assertEqual(mock_server.requests, [])
        no_ai_base, state2 = self.start_live()
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post(no_ai_base + "/api/ai/chat/stream", {"message": "hi"})
        self.assertEqual(ctx.exception.code, 503)

    def test_stream_proxy_reports_upstream_failure_as_sse_error(self):
        mock_server = MockAIServer().start()
        self.addCleanup(mock_server.stop)
        mock_server.set(mode="status", status=401, error_message="bad sk-test-secret-1234567890")
        base, state = self.start_live(config_for(mock_server))
        response = self.post(base + "/api/ai/chat/stream", {"message": "hi"})
        self.assertEqual(response.status, 200)
        events = parse_sse(response.read())
        self.assertEqual([e["type"] for e in events], ["start", "error"])
        message = events[1]["error"]
        self.assertIn("401", message)
        self.assertIn("***", message)
        self.assertNotIn("sk-test-secret-1234567890", message)


if __name__ == "__main__":
    unittest.main()
