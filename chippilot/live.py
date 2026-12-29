"""Localhost bridge for ChipPilot v1.2's engineering reconciliation + live hardware chat.

Serves the single-file chat workspace plus a small token-protected JSON API
that talks to the serial link (chippilot.hardware).  The page can still be
opened directly from disk as an offline simulation; when served from here it
enables the "检测实物 / 运行实测" controls.

It can also be started with an optional OpenAI-compatible AI provider, or the
user can save a provider/API key from the page at runtime.  In that case
/api/ai/chat proxies explanatory replies to the configured service; the API key
stays here in memory. PCB jobs must explicitly opt into constrained route suggestions.

Only 127.0.0.1 is bound.  No request ever flashes or writes firmware.
"""
from __future__ import annotations

import argparse
import base64
import hmac
import json
import secrets
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from . import __version__
from . import ai, compose, idea_delivery
from . import hardware
from . import project_review
from . import reconcile
from . import lceda
from . import design, preflight, studio, file_picker, board_check, restore, route_ai

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "examples" / "chat" / "index.html"
LIVE_MARKER = '<script type="application/json" id="cp-data">'
MAX_BODY = 16 * 1024
AI_MAX_BODY = ai.MAX_REQUEST_BYTES
AI_CONFIG_MAX_BODY = 16 * 1024
PROJECT_REVIEW_MAX_BODY = 16 * 1024
PROJECT_IMPORT_MAX_BODY = 48 * 1024 * 1024


def _json_bytes(payload) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


class LiveState:
    def __init__(self, token: str, serial_port: str | None = None, include_all: bool = False,
                 simulated: bool = False, ai_config: ai.AIConfig | None = None):
        self.token = token
        self.serial_port = serial_port
        self.include_all = include_all
        self.simulated = simulated or hardware.is_virtual(serial_port)
        self.ai_config = ai_config
        self.lock = threading.Lock()
        self.last_result = None
        self.last_action = None
        self.design_stage = ""
        self.idea_files = {}

    def bootstrap_script(self) -> str:
        config=self.ai_config
        payload = {
            "token": self.token,
            "version": "v" + __version__,
            "serialPort": self.serial_port or "",
            "allPorts": self.include_all,
            "simulated": self.simulated,
            "ai": {**config.public(),**config.session_info()} if config else {"enabled": False},
        }
        text = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
        return "<script>window.__CHIP_LIVE__ = " + text + ";</script>\n"


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_handler(state: LiveState, index_path: Path = INDEX, verbose: bool = False):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ChipPilotLive/" + __version__
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            if verbose:
                sys.stderr.write("[live] " + (fmt % args) + "\n")

        def _send(self, status: int, body: bytes, content_type: str, extra=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            # JSON handlers may reject a request without draining its body; close the
            # HTTP/1.1 connection so no unread body can be parsed as the next request.
            self.send_header("Connection", "close")
            self.close_connection = True
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _send_json(self, status: int, payload):
            self._send(status, _json_bytes(payload), "application/json; charset=utf-8")

        def _sse_start(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True

        def _sse_send(self, payload) -> bool:
            data = ("data: " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n\n").encode("utf-8")
            try:
                self.wfile.write(("%X\r\n" % len(data)).encode("ascii") + data + b"\r\n")
                self.wfile.flush()
                return True
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return False

        def _sse_finish(self):
            try:
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass

        def _authorized(self) -> bool:
            supplied = self.headers.get("X-ChipPilot-Token", "")
            return bool(supplied) and supplied.isascii() and hmac.compare_digest(supplied, state.token)

        def _local_request(self):
            port = self.server.server_address[1]
            host = self.headers.get("Host", "").lower()
            origin = self.headers.get("Origin")
            if host not in ("127.0.0.1:%d" % port, "localhost:%d" % port) or (
                    origin and origin != "http://" + host):
                self._send_json(403, {"ok": False, "error": "local requests only"})
                return False
            return True

        def do_GET(self):
            if not self._local_request():
                return
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                try:
                    page = Path(index_path).read_text(encoding="utf-8")
                except OSError as exc:
                    self._send_json(500, {"ok": False, "error": "聊天页缺失：" + str(exc)})
                    return
                if LIVE_MARKER not in page:
                    self._send_json(500, {"ok": False, "error": "聊天页缺少 cp-data 标记"})
                    return
                page = page.replace(LIVE_MARKER, state.bootstrap_script() + LIVE_MARKER, 1)
                self._send(200, page.encode("utf-8"), "text/html; charset=utf-8", {"X-Frame-Options": "DENY"})
                return
            if path == "/api/health":
                self._send_json(200, {
                    "ok": True, "app": "chippilot", "version": __version__, "live": True,
                    "ai": state.ai_config.public() if state.ai_config else {"enabled": False},
                })
                return
            if path == "/studio":
                boards=studio.load(ROOT/"examples/studio/boards.json")
                self._send(200,studio.page(boards,state.token).encode("utf8"),
                           "text/html; charset=utf-8",{"X-Frame-Options":"DENY"})
                return
            if path.startswith("/api/studio/"):
                if not self._authorized():
                    self._send_json(403,{"error":"请从当前本机工作台重新进入"})
                    return
                try:
                    if path=="/api/studio/history":
                        self._send_json(200,studio.history(design.DEFAULT_OUT))
                        return
                    action,job_id=path[len("/api/studio/"):].split("/")
                    job=studio.resolve_job(design.DEFAULT_OUT,job_id)
                    if action=="board":
                        report=studio.verify(job)
                        self._send_json(200,studio.snapshot(job,report))
                    elif action=="bundle":
                        data=studio.bundle(job)
                        self._send(200,data,"application/zip",{
                            "Content-Disposition":f'attachment; filename="{job_id}.zip"'})
                    else:
                        raise ValueError("未知复盘操作")
                except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError) as exc:
                    self._send_json(400,{"error":str(exc)[:350] or "读取任务失败"})
                return
            if path == "/api/design/status":
                if not self._authorized():
                    self._send_json(403, {"ok":False,"error":"missing or bad token"})
                    return
                self._send_json(200, {"ok":True,"stage":state.design_stage})
                return
            if path == "/api/hardware/last":
                if not self._authorized():
                    self._send_json(403, {"ok": False, "error": "missing or bad token"})
                    return
                self._send_json(200, {"ok": True, "action": state.last_action, "result": state.last_result})
                return
            self._send_json(404, {"ok": False, "error": "not found"})

        def _handle_ai(self):
            if not self._authorized():
                self._send_json(403, {"ok": False, "error": "missing or bad token"})
                return
            config = state.ai_config
            if config is None:
                self._send_json(503, {
                    "ok": False,
                    "error": "AI 解释未配置；请在页面「AI 接口设置」里填写并保存 API Key，或用 chat.cmd --ai-provider deepseek|openai|ollama|compatible 启动。",
                })
                return
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                self._send_json(400, {"ok": False, "error": "bad content length"})
                return
            if length <= 0:
                self._send_json(400, {"ok": False, "error": "invalid JSON: empty body"})
                return
            if length > AI_MAX_BODY:
                self._send_json(413, {"ok": False, "error": "request too large"})
                return
            raw = self.rfile.read(length)
            try:
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("JSON object required")
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": "invalid JSON: " + str(exc)})
                return
            if not isinstance(body.get("message"), str):
                self._send_json(400, {"ok": False, "error": "message must be a string"})
                return
            try:
                result = ai.chat(
                    config,
                    body.get("message", ""),
                    context=body.get("context"),
                    history=body.get("history"),
                )
            except ai.AIInputError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            except ai.AICallError as exc:
                self._send_json(502, {"ok": False, "error": str(exc)})
                return
            except Exception as exc:  # defensive: never crash the server / leak details
                if verbose:
                    sys.stderr.write("[live] AI internal error: %s\n" % type(exc).__name__)
                self._send_json(500, {"ok": False, "error": "AI 调用发生内部错误。"})
                return
            self._send_json(200, {"ok": True, "result": result})

        def _handle_ai_config(self):
            if not self._authorized():
                self._send_json(403, {"ok": False, "error": "missing or bad token"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                self._send_json(400, {"ok": False, "error": "bad content length"})
                return
            if length <= 0 or length > AI_CONFIG_MAX_BODY:
                self._send_json(400 if length <= 0 else 413, {"ok": False, "error": "invalid or too large request body"})
                return
            raw = self.rfile.read(length)
            try:
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("JSON object required")
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": "invalid JSON: " + str(exc)})
                return
            fields = {}
            for name in ("provider", "model", "base_url", "api_key"):
                value = body.get(name, "")
                if value is None:
                    value = ""
                if not isinstance(value, str):
                    self._send_json(400, {"ok": False, "error": name + " must be a string"})
                    return
                fields[name] = value.strip()
            existing = state.ai_config
            provider = fields["provider"].lower() or (existing.provider if existing else "")
            if provider not in ai.PROVIDERS:
                self._send_json(400, {"ok": False, "error": "不支持的 AI 服务商；可选：" + " / ".join(ai.PROVIDERS)})
                return
            same_provider = bool(existing and existing.provider == provider)
            base_arg = fields["base_url"] or (existing.base_url if same_provider else "")
            model_arg = fields["model"] or (existing.model if same_provider else "")
            key_arg = fields["api_key"] or None
            if key_arg is None and same_provider:
                # Reuse the in-memory key only for the same provider and unchanged endpoint.
                if not fields["base_url"] or fields["base_url"].rstrip("/") == existing.base_url:
                    key_arg = existing.api_key or None
            try:
                config = ai.resolve_config(
                    provider=provider,
                    model=model_arg,
                    base_url=base_arg,
                    timeout=existing.timeout if same_provider and existing else None,
                    api_key=key_arg,
                )
            except ai.AIConfigError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            if body.get("chatEnabled") is False:
                from dataclasses import replace
                config=replace(config,chat_enabled=False)
            state.ai_config = config
            self._send_json(200, {"ok": True, "result": config.public(), "session": config.session_info()})

        def _handle_ai_stream(self):
            if not self._authorized():
                self._send_json(403, {"ok": False, "error": "missing or bad token"})
                return
            config = state.ai_config
            if config is None:
                self._send_json(503, {
                    "ok": False,
                    "error": "AI 解释未配置；请在页面「AI 接口设置」里填写并保存 API Key，或用 chat.cmd --ai-provider deepseek|openai|ollama|compatible 启动。",
                })
                return
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                self._send_json(400, {"ok": False, "error": "bad content length"})
                return
            if length <= 0:
                self._send_json(400, {"ok": False, "error": "invalid JSON: empty body"})
                return
            if length > AI_MAX_BODY:
                self._send_json(413, {"ok": False, "error": "request too large"})
                return
            raw = self.rfile.read(length)
            try:
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("JSON object required")
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": "invalid JSON: " + str(exc)})
                return
            if not isinstance(body.get("message"), str):
                self._send_json(400, {"ok": False, "error": "message must be a string"})
                return
            try:
                # Validate message/context/history before committing to an SSE response.
                ai.build_messages(body.get("message", ""), context=body.get("context"), history=body.get("history"))
            except ai.AIInputError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return

            self._sse_start()
            self._sse_send({"type": "start", "model": config.model, "provider": config.provider, "label": config.label})
            iterator = None
            try:
                iterator = ai.chat_stream(
                    config,
                    body.get("message", ""),
                    context=body.get("context"),
                    history=body.get("history"),
                )
                for event in iterator:
                    etype = event.get("type")
                    if etype == "done":
                        event = dict(event)
                        event.setdefault("provider", config.provider)
                        event.setdefault("label", config.label)
                        self._sse_send(event)
                        break
                    if etype in ("delta", "reasoning"):
                        if not self._sse_send(event):
                            break
            except ai.AIInputError as exc:
                self._sse_send({"type": "error", "error": str(exc)})
            except ai.AICallError as exc:
                self._sse_send({"type": "error", "error": str(exc)})
            except Exception as exc:  # defensive: keep the SSE connection well-formed
                if verbose:
                    sys.stderr.write("[live] AI stream internal error: %s\n" % type(exc).__name__)
                self._sse_send({"type": "error", "error": "AI 调用发生内部错误。"})
            finally:
                if iterator is not None:
                    try:
                        iterator.close()
                    except Exception:
                        pass
                self._sse_finish()

        def _handle_ai_clear(self):
            if not self._authorized():
                self._send_json(403, {"ok": False, "error": "missing or bad token"})
                return
            state.ai_config = None
            self._send_json(200, {"ok": True, "result": {"enabled": False}})

        def _handle_project_review(self):
            if not self._authorized():
                self._send_json(403, {"ok": False, "error": "missing or bad token"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                self._send_json(400, {"ok": False, "error": "bad content length"})
                return
            if length <= 0:
                self._send_json(400, {"ok": False, "error": "invalid JSON: empty body"})
                return
            if length > PROJECT_REVIEW_MAX_BODY:
                self._send_json(413, {"ok": False, "error": "request too large"})
                return
            raw = self.rfile.read(length)
            try:
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("JSON object required")
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": "invalid JSON: " + str(exc)})
                return
            target = body.get("path")
            if not isinstance(target, str) or not target.strip():
                self._send_json(400, {"ok": False, "error": "path must be a non-empty string"})
                return
            try:
                report = project_review.review_project(target.strip())
            except project_review.ReviewError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            except Exception as exc:  # defensive: never crash the server / leak details
                if verbose:
                    sys.stderr.write("[live] project review internal error: %s\n" % type(exc).__name__)
                self._send_json(500, {"ok": False, "error": "工程审阅发生内部错误。"})
                return
            self._send_json(200, {"ok": True, "result": report})

        def _handle_project_import(self):
            if not self._authorized():
                self._send_json(403, {"ok": False, "error": "missing or bad token"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                self._send_json(400, {"ok": False, "error": "bad content length"})
                return
            if length <= 0:
                self._send_json(400, {"ok": False, "error": "invalid JSON: empty body"})
                return
            if length > PROJECT_IMPORT_MAX_BODY:
                self._send_json(413, {"ok": False, "error": "导入内容过大（上限约 48 MB 请求 / 32 MB 解压后）；请精简工程或只导入必要文件。"})
                return
            raw = self.rfile.read(length)
            try:
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("JSON object required")
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": "invalid JSON: " + str(exc)})
                return
            try:
                report = project_review.review_upload(
                    body.get("files"),
                    name=body.get("name") if isinstance(body.get("name"), str) else "导入工程",
                )
            except project_review.ReviewError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            except Exception as exc:  # defensive
                if verbose:
                    sys.stderr.write("[live] project import internal error: %s\n" % type(exc).__name__)
                self._send_json(500, {"ok": False, "error": "工程导入审阅发生内部错误。"})
                return
            self._send_json(200, {"ok": True, "result": report})

        def _handle_project_reconcile(self):
            if not self._authorized():
                self._send_json(403, {"ok": False, "error": "missing or bad token"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                self._send_json(400, {"ok": False, "error": "bad content length"})
                return
            if length <= 0:
                self._send_json(400, {"ok": False, "error": "invalid JSON: empty body"})
                return
            if length > PROJECT_IMPORT_MAX_BODY:
                self._send_json(413, {"ok": False, "error": "对账请求过大；请精简工程文件。"})
                return
            raw = self.rfile.read(length)
            try:
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("JSON object required")
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": "invalid JSON: " + str(exc)})
                return
            try:
                report = reconcile.reconcile(
                    body.get("software"),
                    body.get("hardware"),
                    mcu_designator=body.get("mcuDesignator") if isinstance(body.get("mcuDesignator"), str) else None,
                )
            except project_review.ReviewError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            except Exception as exc:  # defensive
                if verbose:
                    sys.stderr.write("[live] reconcile internal error: %s\n" % type(exc).__name__)
                self._send_json(500, {"ok": False, "error": "工程对账发生内部错误。"})
                return
            self._send_json(200, {"ok": True, "result": report})

        def _handle_lceda_status(self):
            if not self._authorized():
                self._send_json(403, {"ok": False, "error": "missing or bad token"})
                return
            length = 0
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                self._send_json(400, {"ok": False, "error": "bad content length"})
                return
            if length > 4096:
                self._send_json(413, {"ok": False, "error": "request too large"})
                return
            refresh = False
            if length:
                raw = self.rfile.read(length)
                try:
                    body = json.loads(raw.decode("utf-8")) if raw else {}
                    refresh = bool(isinstance(body, dict) and body.get("refresh"))
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": "invalid JSON: " + str(exc)})
                    return
            try:
                result = lceda.status(force=refresh)
            except Exception as exc:
                if verbose:
                    sys.stderr.write("[live] lceda status error: %s\n" % type(exc).__name__)
                self._send_json(500, {"ok": False, "error": "嘉立创EDA CLI 状态检查失败。"})
                return
            self._send_json(200, {"ok": True, "result": result})

        def _handle_idea(self, action):
            if not self._authorized():
                self._send_json(403,{"ok":False,"error":"missing or bad token"})
                return
            draft=None

            def register(result):
                directory=Path(result["directory"])
                archive=directory.parent/"ChipIdea.zip"
                stamp=None
                if result.get("stage")=="layout":
                    stamp=design.digest(directory/"layout-manifest.json")
                handle=secrets.token_hex(16)
                state.idea_files[handle]=(archive,design.digest(archive),stamp)
                return dict(result,id=handle)

            def remember(result):
                nonlocal draft
                draft=register(result)

            def attach_images(result):
                folder=Path(result["directory"])
                for key,name in (("boardImage","board.png"),("image","schematic.png")):
                    if (folder/name).is_file():
                        result[key]=base64.b64encode((folder/name).read_bytes()).decode("ascii")

            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=8192:
                    raise ValueError("请求长度无效")
                body=json.loads(self.rfile.read(size),object_pairs_hook=route_ai.unique)
                if type(body) is not dict:
                    raise ValueError("请求格式无效")
                if action=="download":
                    entry=state.idea_files.get(body.get("id"))
                    if not entry:
                        raise ValueError("请从当前会话生成或到 idea-runs 查看历史文件")
                    archive,digest,_=entry
                    if archive.is_symlink() or design.digest(archive)!=digest:
                        raise ValueError("交付包已改变，请重新生成")
                    self._send(200,archive.read_bytes(),"application/zip",{
                        "Content-Disposition":'attachment; filename="ChipIdea.zip"'})
                    return
                if action=="plan":
                    cfg=None
                    if body.get("source")=="api":
                        cfg=state.ai_config
                        if cfg is None or body.get("revision")!=cfg.revision:
                            raise ValueError("请先检查 AI 接口设置，再重新规划")
                    elif body.get("source")!="local":
                        raise ValueError("请选择规划方式")
                    result=compose.describe(compose.plan(body.get("text"),cfg))
                    result.update(source=cfg.model if cfg else "本机规则")
                elif action in ("build","route"):
                    if action=="build":
                        data=compose.validate(body.get("plan"))
                        auto=body.get("autoRoute",True)
                        if type(auto) is not bool:
                            raise ValueError("自动布线选项无效")
                    else:
                        if set(body)!={"id"} or type(body.get("id")) is not str:
                            raise ValueError("续布仅接受本会话的底稿编号")
                        entry=state.idea_files.get(body["id"])
                        if not entry or not entry[2]:
                            raise ValueError("请选择当前会话的未布线底稿")
                        archive,digest,stamp=entry
                        if archive.is_symlink() or design.digest(archive)!=digest:
                            raise ValueError("底稿包已改变，停止布线")
                    if not design.LOCK.acquire(blocking=False):
                        self._send_json(409,{"ok":False,"error":"本机正在设计，请稍后再试"})
                        return
                    try:
                        def progress(msg):
                            state.design_stage=msg
                        if action=="build":
                            raw=idea_delivery.build(data,progress=progress,auto_route=auto,on_layout=remember)
                            result=draft if draft and not auto else register(raw)
                            if draft and auto:
                                result["layoutId"]=draft["id"]
                        else:
                            raw=idea_delivery.route_layout(archive.parent/"Project",progress,expected_digest=stamp)
                            result=register(raw)
                            result["layoutId"]=body["id"]
                        attach_images(result)
                    finally:
                        state.design_stage=""
                        design.LOCK.release()
                else:
                    raise ValueError("未知工程操作")
                self._send_json(200,{"ok":True,"result":result})
            except (ValueError,TypeError,OSError,KeyError,RecursionError) as exc:
                error={"ok":False,"error":str(exc)[:600] or "想法建工程失败"}
                if draft:
                    error["layout"]=draft
                self._send_json(400,error)

        def _handle_route_probe(self):
            if not self._authorized():
                self._send_json(403,{"ok":False,"error":"missing or bad token"})
                return
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=256:
                    raise ValueError("请求长度无效")
                body=json.loads(self.rfile.read(size))
                config=state.ai_config
                route_ai.validate_config(config)
                if body!={"revision":config.revision}:
                    raise ValueError("AI 设置已经变更，请刷新后重试")
                route_ai.probe(config)
                self._send_json(200,{"ok":True,"result":{"passed":True}})
            except (ValueError,TypeError) as exc:
                self._send_json(400,{"ok":False,"error":str(exc)})

        def _handle_design(self,check_only=False):
            if not self._authorized():
                self._send_json(403, {"ok":False,"error":"missing or bad token"})
                return
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=8192:
                    raise ValueError("请求长度无效")
                body=json.loads(self.rfile.read(length))
                if not isinstance(body,dict) or not isinstance(body.get("route"),bool):
                    raise ValueError("需要指定布线模式")
                source=body.get("source","")
                rules=body.get("rules","")
                ioc=body.get("ioc","")
                if any(not isinstance(s,str) or s.replace("\\","/").startswith("//") for s in (source,ioc,rules)):
                    raise ValueError("仅支持本机工程路径")
                if ioc:
                    if Path(ioc).suffix.lower()!=".ioc":
                        raise ValueError("请选择 .ioc 文件")
                    ioc=ROOT/Path(ioc)
                if rules:
                    if Path(rules).suffix.lower()!=".json":
                        raise ValueError("规则文件须为 JSON")
                    rules=ROOT/Path(rules)
                existing=body.get("existing",False)
                key=body.get("baseline")
                if key is not None and (not existing or not isinstance(key,str) or not key):
                    raise ValueError("请选择补线基准")
                if key is not None:
                    if Path(source).suffix.lower()!=".eprj3":
                        raise ValueError("补线需要 .eprj3 工程")
                    restore.baseline(key)
                if type(existing)!=bool or (existing and (not source or ioc or rules or body.get("rename") or body["route"])):
                    raise ValueError("已有板体检需要工程文件，不接受改名、改脚或布线选项")
                strategy=route_ai.from_ui(body.get("aiRouting"),state.ai_config,body["route"] and not existing)
                src=Path(source) if source else design.DEMO
                if not src.is_absolute():
                    src=ROOT/src
            except (ValueError, TypeError, OSError, KeyError) as exc:
                self._send_json(400, {"ok":False,"error":str(exc)})
                return
            if check_only:
                checks=preflight.inspect(src,existing=existing,route=body["route"],ioc=ioc or None,
                                         rules=rules or None,rename=body.get("rename"))
                if key:
                    checks["checks"].append(dict(level="warn",title="补线基准",detail=key+" · 仅校验基准可读，生成前会核对完整铜线"))
                if isinstance(strategy,route_ai.Replay):
                    checks["checks"].append(dict(level="warn",title="离线策略",
                        detail=strategy.source.stem+" · 生成时复核布局和规则，一致后复用策略，无 API 调用"))
                elif strategy:
                    checks["checks"].append(dict(level="pass",title="AI 布线配置",
                        detail=strategy.config.model+" · "+route_ai.GOALS[strategy.goal]+f" · 预检未请求 API，生成时最多 {strategy.rounds} 次，发送编号摘要与偏好"))
                self._send_json(200,checks)
                return
            if not design.LOCK.acquire(blocking=False):
                self._send_json(409, {"ok":False,"error":"设计任务进行中，请稍后再试"})
                return
            try:
                state.design_stage="正在检查输入文件"
                if key:
                    result=restore.run(src,key=key,progress=lambda msg:setattr(state,"design_stage",msg))
                elif existing:
                    result=board_check.run(src,progress=lambda msg:setattr(state,"design_stage",msg))
                else:
                    result=design.build(src,route=body["route"],ioc=ioc or None,rules=rules or None,
                                    rename=body.get("rename"),strategy=strategy,
                                    progress=lambda msg:setattr(state,"design_stage",msg))
                images={}
                for name in ("schematic.png","board.png"):
                    if name in result.get("previews",[]):
                        images[name]=base64.b64encode((Path(result["directory"])/name).read_bytes()).decode("ascii")
                payload={"ok":True,"result":result,"images":images}
                status=200
            except Exception as exc:
                payload={"ok":False,"error":str(exc)[:600] or "生成失败，详见 design-runs 下的报告"}
                status=400
            finally:
                state.design_stage=""
                design.LOCK.release()
            self._send_json(status,payload)

        def do_POST(self):
            if not self._local_request():
                return
            path = urlparse(self.path).path
            if path == "/api/ai/chat":
                self._handle_ai()
                return
            if path == "/api/ai/chat/stream":
                self._handle_ai_stream()
                return
            if path == "/api/project/review":
                self._handle_project_review()
                return
            if path == "/api/project/review-import":
                self._handle_project_import()
                return
            if path == "/api/project/reconcile":
                self._handle_project_reconcile()
                return
            if path.startswith("/api/design/pick/"):
                if not self._authorized():
                    self._send_json(403,{"error":"missing or bad token"})
                    return
                try:
                    kind=path[len("/api/design/pick/"):]
                    result=file_picker.pick(kind)
                    self._send_json(200,{"path":result})
                except ValueError as exc:
                    self._send_json(400,{"error":str(exc)})
                return
            if path.startswith("/api/idea/"):
                self._handle_idea(path[len("/api/idea/"):])
                return
            if path == "/api/design/preflight":
                self._handle_design(check_only=True)
                return
            if path == "/api/design/build":
                self._handle_design()
                return
            if path == "/api/lceda/status":
                self._handle_lceda_status()
                return
            if path == "/api/ai/route-probe":
                self._handle_route_probe()
                return
            if path == "/api/ai/config":
                self._handle_ai_config()
                return
            if path == "/api/ai/clear":
                self._handle_ai_clear()
                return
            action = None
            if path == "/api/hardware/detect":
                action = "detect"
            elif path == "/api/hardware/measure":
                action = "measure"
            elif path == "/api/hardware/diagnose":
                action = "diagnose"
            if action is None:
                self._send_json(404, {"ok": False, "error": "not found"})
                return
            if not self._authorized():
                self._send_json(403, {"ok": False, "error": "missing or bad token"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                self._send_json(400, {"ok": False, "error": "bad content length"})
                return
            if length < 0 or length > MAX_BODY:
                self._send_json(413, {"ok": False, "error": "request too large"})
                return
            raw = self.rfile.read(length) if length else b""
            try:
                body = json.loads(raw.decode("utf-8")) if raw else {}
                if not isinstance(body, dict):
                    raise ValueError("JSON object required")
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": "invalid JSON: " + str(exc)})
                return

            port = body.get("port", state.serial_port)
            if (port is not None and (not isinstance(port, str) or not port.strip())) or (
                    state.serial_port and port != state.serial_port):
                self._send_json(400, {"ok": False, "error": "请使用启动时指定的串口"})
                return
            include_all = state.include_all
            if "all_ports" in body and body["all_ports"] is not include_all:
                self._send_json(400, {"ok": False, "error": "请在启动时配置 --all-ports"})
                return

            with state.lock:
                try:
                    if port and not state.serial_port:
                        if hardware.is_virtual(port):
                            prefix = "socket://127.0.0.1:"
                            if not port.startswith(prefix) or not port.removeprefix(prefix).isdigit():
                                self._send_json(400, {"ok": False, "error": "模拟设备仅限本机端口"})
                                return
                        elif not any(p["port"] == port and (include_all or p["kind"] != "bluetooth")
                                     for p in hardware.list_serial_ports()):
                            self._send_json(400, {"ok": False, "error": "所选串口不可用，请重新诊断"})
                            return
                    if action == "diagnose":
                        result = hardware.diagnose_hardware(port, include_all=include_all)
                        self._send_json(200, {"ok": True, "action": action, "result": result})
                        return
                    if action == "measure":
                        result = hardware.measure_hardware(port, include_all=include_all)
                    else:
                        result = hardware.detect_hardware(port, include_all=include_all)
                    if state.simulated and isinstance(result, dict):
                        result = dict(result)
                        result["simulated"] = True
                    state.last_action = action
                    state.last_result = result
                except Exception as exc:  # defensive: never crash the server
                    self._send_json(500, {"ok": False, "error": str(exc)})
                    return

            self._send_json(200, {"ok": True, "action": action, "result": result})

    return Handler


def create_server(http_port: int = 8765, serial_port: str | None = None, include_all: bool = False,
                  token: str | None = None, host: str = "127.0.0.1", index_path: Path = INDEX,
                  verbose: bool = False, simulated: bool = False, ai_config: ai.AIConfig | None = None):
    if host != "127.0.0.1":
        raise ValueError("本地桥只允许监听 127.0.0.1")
    state = LiveState(token or secrets.token_urlsafe(24), serial_port=serial_port,
                      include_all=include_all, simulated=simulated, ai_config=ai_config)
    handler = make_handler(state, index_path=index_path, verbose=verbose)
    server = _Server((host, int(http_port)), handler)
    return server, state


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="启动 ChipPilot v1.2 本地工程对账与实物桥工作台")
    parser.add_argument("--http-port", type=int, default=8765, help="本地 HTTP 端口（默认 8765；0 表示自动选择）")
    parser.add_argument("--serial-port", help="串口或 pyserial URL（例如 COM5 / socket://127.0.0.1:9401）；不填则自动扫描 USB 串口")
    parser.add_argument("--all-ports", action="store_true", help="检测时把蓝牙等串口也纳入尝试（默认跳过）")
    parser.add_argument("--simulated", action="store_true", help="仅用于测试/演示：把结果显示为模拟设备（非实物），不会用于真实检测")
    parser.add_argument("--ai-provider", choices=sorted(ai.PROVIDERS),
                        help="可选 AI 解释与布线，支持 deepseek / openai / ollama / compatible；不填则只用规则对话")
    parser.add_argument("--ai-model", help="AI 模型名（随 provider 有默认；如 deepseek-flash、qwen2.5:7b）")
    parser.add_argument("--ai-base-url", help="兼容接口根地址（按服务商要求填写，支持 CHIPPILOT_AI_BASE_URL）")
    parser.add_argument("--ai-timeout", type=float, help="AI 请求超时秒数（默认 45）")
    parser.add_argument("--no-open", action="store_true", help="只启动服务，不自动打开浏览器")
    parser.add_argument("--verbose", action="store_true", help="打印 HTTP 访问日志")
    args = parser.parse_args(argv)
    try:
        ai_config = ai.resolve_config(
            provider=args.ai_provider,
            model=args.ai_model,
            base_url=args.ai_base_url,
            timeout=args.ai_timeout,
        )
    except ai.AIConfigError as exc:
        print("AI 解释配置错误：" + str(exc))
        return 2

    try:
        server, state = create_server(args.http_port, args.serial_port, args.all_ports,
                                      verbose=args.verbose, simulated=args.simulated, ai_config=ai_config)
    except OSError as exc:
        if args.http_port == 0:
            print("无法绑定本地 HTTP 端口：" + str(exc))
            return 2
        try:
            server, state = create_server(0, args.serial_port, args.all_ports,
                                          verbose=args.verbose, simulated=args.simulated, ai_config=ai_config)
        except OSError as exc2:
            print("无法绑定本地 HTTP 端口：" + str(exc2))
            return 2
        print("端口 %s 已占用，改用自动端口。" % args.http_port)

    host, port = server.server_address[:2]
    url = "http://127.0.0.1:%d/" % port
    print("ChipPilot v%s 本地实物桥已启动：%s" % (__version__, url))
    if ai_config:
        print("AI 解释：已启用 %s / %s（仅补充解释；会把你输入的问题、最近对话与实验摘要发送给该服务）。"
              % (ai_config.label, ai_config.model))
    else:
        print("AI 解释：未启用（仅规则对话；可用 --ai-provider deepseek|openai|ollama|compatible 开启）。")
    if state.simulated:
        print("当前为模拟模式，结果不能证明已连接真实硬件。")
    if args.serial_port:
        print("串口已指定：%s" % args.serial_port)
    else:
        print("串口：自动扫描 USB 串口（蓝牙串口默认跳过；可用 --serial-port 指定）。")
    print("提示：在页面右侧「实物检测」点击「检测实物」。此服务只监听本机；不会烧录或修改固件。")
    print("按 Ctrl+C 结束并关闭本地服务。", flush=True)
    if not args.no_open:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        print("\n已停止本地实物桥。")
    finally:
        try:
            server.server_close()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
