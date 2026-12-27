"""Embedded driver for the JLCEDA Pro (嘉立创EDA专业版) built-in CLI.

The desktop client (>= 4.1.70) ships the CLI itself; it cannot be copied into a
project as a standalone tool (about 1 GB, licensed desktop application).  What
*is* embedded here is the complete driver used by ChipPilot:

  * auto-locate the installed ``lceda-pro.exe`` / ``easyeda-pro.exe``;
  * read-only status (version, bridge, sessions, docs location);
  * headless open + JavaScript invocation + guaranteed session shutdown;
  * project extraction (BOM, Protel netlists, schematic/PCB DRC) for
    ``project_review`` and ``reconcile``;
  * a small command line: ``python -B -m chippilot.lceda ...`` / ``lceda.cmd``.

The status and extraction commands stay read-only. chippilot.design reuses
the CLI transport separately to edit independent copies. Neither flashes firmware.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DRIVER_NAME = "chippilot.lceda"
CLI_MIN_VERSION = "4.1.70"
DEFAULT_PATHS = [
    r"D:\lceda-pro\lceda-pro.exe",
    r"C:\Program Files\lceda-pro\lceda-pro.exe",
    r"C:\Program Files (x86)\lceda-pro\lceda-pro.exe",
    r"C:\Program Files\EasyEDA Pro\easyeda-pro.exe",
    r"C:\Program Files (x86)\EasyEDA Pro\easyeda-pro.exe",
]
_STATUS_CACHE = {"key": None, "at": 0.0, "value": None}
_STATUS_TTL = 15.0


class LcedaError(RuntimeError):
    """User-readable failure of the LCEDA CLI driver."""


EXTRACT_JS = r"""
const ready = await eda.dmt_Project.waitForReady(undefined, 30000);
if (!ready) throw new Error('LCEDA 工程在 30 秒内未就绪');
const info = await eda.dmt_Project.getCurrentProjectInfo();
if (!info) throw new Error('LCEDA 工程未就绪或未加载');
const out = { title: info.friendlyName || info.name || '', boards: [] };
const boards = (info.data || []);
for (const b of boards) {
  const row = { board: b.name || '', schName: b.schematic && b.schematic.name || '', pcbName: b.pcb && b.pcb.name || '' };
  try {
    const page = b.schematic && b.schematic.page && b.schematic.page[0];
    if (page) {
      const tab = await eda.dmt_EditorControl.openDocument(page.uuid);
      if (!tab || !(await eda.dmt_EditorControl.waitForDocumentReady(tab))) throw new Error('原理图图页未就绪');
      const bom = await eda.sch_ManufactureData.getBomFile('bom', 'csv');
      if (bom) { row.bomName = bom.name; row.bomSize = bom.size; row.bomText = (await bom.text()).slice(0, 300000); }
      const nf = await eda.sch_ManufactureData.getNetlistFile('net', 'Protel2');
      if (nf) { row.netName = nf.name; row.netSize = nf.size; row.netText = (await nf.text()).slice(0, 300000); }
      row.schDrc = await eda.sch_Drc.check(true, false, true);
    } else { row.schErr = 'no schematic page'; }
  } catch (e) { row.schErr = String(e); }
  try {
    if (b.pcb) {
      const ptab = await eda.dmt_EditorControl.openDocument(b.pcb.uuid);
      if (!ptab || !(await eda.dmt_EditorControl.waitForDocumentReady(ptab))) throw new Error('PCB 文档未就绪');
      row.pcbDrc = await eda.pcb_Drc.check(true, false, true);
      const pnf = await eda.pcb_ManufactureData.getNetlistFile('pnet', 'Protel2');
      if (pnf) { row.pcbNetName = pnf.name; row.pcbNetSize = pnf.size; row.pcbNetText = (await pnf.text()).slice(0, 300000); }
    } else { row.pcbErr = 'no PCB'; }
  } catch (e) { row.pcbErr = String(e); }
  out.boards.push(row);
}
return out;
"""


def _candidate_paths(exe=None):
    out = []
    if exe:
        out.append(str(exe))
    env = os.environ.get("CHIPPILOT_LCEDA_EXE")
    if env:
        out.append(env)
    for name in ("lceda-pro", "easyeda-pro", "lceda-pro.exe", "easyeda-pro.exe"):
        found = shutil.which(name)
        if found:
            out.append(found)
    out.extend(DEFAULT_PATHS)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        for name in ("lceda-pro", "easyeda-pro", "LCEDA Pro", "EasyEDA Pro"):
            out.append(str(Path(local) / "Programs" / name / ("lceda-pro.exe" if "lceda" in name.lower() or "LCEDA" in name else "easyeda-pro.exe")))
    seen = set()
    uniq = []
    for c in out:
        if c and c not in seen:
            seen.add(c)
            uniq.append(c)
    return uniq


def find_cli(exe=None):
    """Locate the installed JLCEDA Pro CLI executable; never installs anything."""
    for candidate in _candidate_paths(exe):
        p = Path(candidate)
        if p.is_file():
            return str(p)
    raise LcedaError(
        "未找到本机嘉立创EDA专业版 CLI（需要桌面客户端 4.1.70+）。"
        "请安装嘉立创EDA专业版，或设置环境变量 CHIPPILOT_LCEDA_EXE 指向 lceda-pro.exe / easyeda-pro.exe；"
        "也可用 --exe 指定。.epro2 归档仍可直接解析。"
    )


def _decode_output(raw, stderr=b""):
    raw = raw or b""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16", errors="replace")
    else:
        text = raw.decode("utf-8-sig", errors="replace")
    if not text.strip():
        text = (stderr or b"").decode("utf-8", errors="replace")
    return text


def _parse_envelope(text):
    start = text.find("{")
    payload = None
    if start >= 0:
        try:
            payload = json.loads(text[start:], strict=False)
        except Exception:
            payload = None
    return payload


def run_raw(args, timeout=90, exe=None):
    """Run one LCEDA CLI command and return (returncode, stdout_text, stderr_text)."""
    exe_path = find_cli(exe)
    try:
        proc = subprocess.run(
            [exe_path] + [str(a) for a in args],
            cwd=str(Path(exe_path).parent),
            input=b"",
            capture_output=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise LcedaError("LCEDA CLI 在 %s 秒内没有完成操作。" % timeout) from None
    except OSError as exc:
        raise LcedaError("无法启动 LCEDA CLI：" + str(exc)) from None
    text = _decode_output(proc.stdout, proc.stderr)
    return proc.returncode, text, (proc.stderr or b"").decode("utf-8", errors="replace")


def run(args, timeout=90, exe=None):
    """Run an LCEDA CLI command and return the envelope's ``value``."""
    rc, text, stderr = run_raw(args, timeout=timeout, exe=exe)
    payload = _parse_envelope(text)
    if payload is None:
        tail = (text or stderr).strip()[-400:]
        raise LcedaError("LCEDA CLI 未返回可解析的 JSON（退出码 %s）：%s" % (rc, tail or "无输出"))
    if not payload.get("ok"):
        err = payload.get("error") or {}
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raise LcedaError("LCEDA CLI：" + (msg or "调用失败"))
    return payload.get("value")


def help_text(exe=None):
    exe_path = find_cli(exe)
    try:
        proc = subprocess.run([exe_path, "--help"], cwd=str(Path(exe_path).parent), input=b"",
                              capture_output=True, timeout=25)
    except subprocess.TimeoutExpired:
        raise LcedaError("LCEDA CLI --help 超时。") from None
    except OSError as exc:
        raise LcedaError("无法启动 LCEDA CLI：" + str(exc)) from None
    return _decode_output(proc.stdout, proc.stderr)


def parse_version(text):
    """Parse the product/version header printed by ``lceda-pro --help``."""
    m = re.search(r"(JLCEDA Pro|EasyEDA Pro)\s+([0-9][0-9A-Za-z._-]*)", str(text or ""))
    if not m:
        return {"product": "", "version": ""}
    return {"product": m.group(1), "version": m.group(2)}


def doctor(exe=None, timeout=25):
    """Probe the bridge without opening a project/session."""
    return run(["doctor"], timeout=timeout, exe=exe)


def sessions(exe=None):
    value = run(["session", "list"], timeout=25, exe=exe)
    return value if isinstance(value, list) else []


def close_session(session_id, destroy=True, exe=None):
    args = ["session", "close", "--session", str(session_id)]
    if destroy:
        args.append("--destroy")
    return run(args, timeout=30, exe=exe)


def status(force=False, exe=None):
    """Read-only status used by the UI/CLI. Cached briefly; never opens a project."""
    now = time.monotonic()
    key = (str(exe or ""), os.environ.get("CHIPPILOT_LCEDA_EXE", ""))
    if not force and _STATUS_CACHE["key"] == key and now - _STATUS_CACHE["at"] < _STATUS_TTL:
        cached = dict(_STATUS_CACHE["value"])
        cached["cached"] = True
        return cached
    out = {
        "found": False,
        "driver": DRIVER_NAME,
        "embedded": True,
        "minimumVersion": CLI_MIN_VERSION,
        "path": "",
        "product": "",
        "version": "",
        "bridge": None,
        "bridgeConnected": False,
        "sessions": [],
        "activeSessions": [],
        "docsDir": "",
        "docsAvailable": False,
        "error": "",
    }
    try:
        exe_path = find_cli(exe)
    except LcedaError as exc:
        out["error"] = str(exc)
        out["searched"] = _candidate_paths(exe)
        _STATUS_CACHE.update({"key": key, "at": now, "value": out})
        return out

    out["path"] = exe_path
    out["found"] = True
    out["docsDir"] = str(Path(exe_path).parent / "docs")
    out["docsAvailable"] = Path(out["docsDir"]).is_dir()

    try:
        info = parse_version(help_text(exe_path))
        out.update(info)
    except LcedaError as exc:
        out["error"] = str(exc)

    try:
        bridge = doctor(exe_path, timeout=20)
        out["bridge"] = bridge
        out["bridgeConnected"] = bool(isinstance(bridge, dict) and bridge.get("connected"))
        if not out["version"] and isinstance(bridge, dict):
            out["version"] = str(bridge.get("bridgeVersion") or "")
    except LcedaError as exc:
        out["bridgeError"] = str(exc)

    try:
        out["sessions"] = sessions(exe_path)
    except LcedaError as exc:
        out["sessionError"] = str(exc)
    out["activeSessions"] = [s for s in (out.get("sessions") or [])
                             if str(s.get("status") or "").lower() not in ("closed", "destroyed", "aborted")]

    out["ok"] = bool(out["found"] and out["bridgeConnected"])
    _STATUS_CACHE.update({"key": key, "at": now, "value": out})
    result = dict(out)
    result["cached"] = False
    return result


def extract_project(path, exe=None):
    """Open a project headless, run the read-only export/DRC JS, return its value.

    A project is opened in place (no copy); the CLI is never asked to save.
    The session is always closed and temp files are always removed.
    """
    project = Path(path).expanduser().resolve()
    if not project.exists():
        raise LcedaError("找不到嘉立创EDA 工程：" + str(project))
    exe_path = find_cli(exe)
    tmp = tempfile.mkdtemp(prefix="chippilot-lceda-review-")
    session = None
    try:
        opened = run(["open", "--path", str(project).replace("\\", "/"), "--headless", "true"],
                     timeout=90, exe=exe_path)
        session = opened.get("sessionId") if isinstance(opened, dict) else None
        if not session:
            raise LcedaError("LCEDA CLI 没有返回会话 ID。")
        code_file = Path(tmp) / "extract.js"
        code_file.write_text(EXTRACT_JS, encoding="utf-8")
        value = None
        last_error = None
        # The editor may return from ``open`` before the project tree is ready.
        for attempt in range(12):
            try:
                value = run(["invoke", "--session", str(session), "--code-file",
                             str(code_file).replace("\\", "/"), "--timeout", "120000"],
                            timeout=140, exe=exe_path)
            except LcedaError as exc:
                last_error = exc
                if "未就绪" in str(exc) or "未加载" in str(exc):
                    time.sleep(2.0)
                    continue
                raise
            if isinstance(value, dict) and value.get("boards"):
                break
            time.sleep(1.0)
        if value is None and last_error is not None:
            raise last_error
        if not isinstance(value, dict):
            raise LcedaError("LCEDA 读取结果为空或格式异常。")
        return value
    finally:
        if session:
            try:
                close_session(session, destroy=True, exe=exe_path)
            except Exception:
                pass
        shutil.rmtree(tmp, ignore_errors=True)


# --------------------------------------------------------------------- CLI

def _print_status(result):
    if not result.get("found"):
        print("嘉立创EDA CLI：未找到")
        print("  " + (result.get("error") or ""))
        print("  可用 --exe 或 CHIPPILOT_LCEDA_EXE 指定 lceda-pro.exe；需要桌面客户端 4.1.70+。")
        return
    print("嘉立创EDA CLI：已嵌入驱动 %s" % DRIVER_NAME)
    print("  客户端: %s %s" % (result.get("product") or "JLCEDA/EasyEDA Pro", result.get("version") or "?"))
    print("  路径: %s" % result.get("path"))
    print("  桥接: %s" % ("已连接" if result.get("bridgeConnected") else "未连接 / 未就绪"))
    if result.get("bridgeError"):
        print("  桥接错误: %s" % result.get("bridgeError"))
    sessions = result.get("sessions") or []
    print("  会话: %d" % len(sessions))
    for s in sessions[:10]:
        print("    - %s  %s  %s" % (s.get("sessionId"), s.get("status"), s.get("path") or s.get("title") or ""))
    if result.get("docsDir"):
        print("  内置文档目录: %s%s" % (result.get("docsDir"), "" if result.get("docsAvailable") else "（未找到）"))
    print("  驱动内嵌于 ChipPilot；桌面客户端本身不会被复制进项目。")


def _print_extract_summary(value):
    if not isinstance(value, dict):
        print("读取结果:", value)
        return
    print("工程: %s" % (value.get("title") or "（未命名）"))
    for b in value.get("boards") or []:
        print("  板卡: %s" % (b.get("board") or "?"))
        print("    BOM: %s 字节 / %s 字符; 网表: %s 字节 / %s 字符; PCB 网表: %s 字节" % (
            b.get("bomSize"), len(b.get("bomText") or ""), b.get("netSize"), len(b.get("netText") or ""), b.get("pcbNetSize") or 0))
        print("    原理图 DRC: %s 条; PCB DRC: 顶层 %s 组" % (len(b.get("schDrc") or []), len(b.get("pcbDrc") or [])))
        for err in (b.get("schErr"), b.get("pcbErr")):
            if err:
                print("    读取提示: %s" % err)


def _print_report(report):
    print("== ChipPilot · 嘉立创EDA 工程审阅 ==")
    print(report.get("title"))
    s = report.get("summary") or {}
    print("汇总: 错误 %s / 警告 %s / 提示 %s" % (s.get("errors"), s.get("warnings"), s.get("infos")))
    for i, issue in enumerate(report.get("issues") or [], 1):
        print("\n[%d] %s  %s" % (i, (issue.get("severity") or "").upper(), issue.get("title") or ""))
        if issue.get("detail"):
            print("  " + issue.get("detail"))
        if issue.get("evidence"):
            print("  证据: " + issue.get("evidence"))
        if issue.get("suggestion"):
            print("  建议: " + issue.get("suggestion"))


def main(argv=None):
    from . import project_review

    parser = argparse.ArgumentParser(description="ChipPilot 内嵌嘉立创EDA专业版 CLI 驱动（只读）")
    parser.add_argument("--exe", help="lceda-pro.exe / easyeda-pro.exe 路径（默认自动查找）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    sub = parser.add_subparsers(dest="command")
    for name in ("status", "doctor", "sessions"):
        sub.add_parser(name, help={"status": "CLI/桥接/会话状态", "doctor": "同 status", "sessions": "列出编辑器会话"}[name])
    p_close = sub.add_parser("close", help="关闭指定会话（默认 --destroy）")
    p_close.add_argument("session")
    p_close.add_argument("--keep-window", action="store_true", help="不传 --destroy")
    p_extract = sub.add_parser("extract", help="无头打开工程，导出 BOM/网表与 DRC（只读）")
    p_extract.add_argument("path")
    p_report = sub.add_parser("report", help="对单个工程生成审阅报告（只读）")
    p_report.add_argument("path")
    args = parser.parse_args(argv)

    if args.json:
        # argparse positional help is not printed for JSON mode; keep stdout pure JSON.
        pass

    try:
        if args.command in (None, "status", "doctor"):
            result = status(force=True, exe=args.exe)
            if args.json:
                print(json.dumps(result, ensure_ascii=True, indent=2))
            else:
                _print_status(result)
            return 0 if result.get("found") else 1
        if args.command == "sessions":
            result = {"ok": True, "sessions": sessions(exe=args.exe)}
            if args.json:
                print(json.dumps(result, ensure_ascii=True, indent=2))
            else:
                for s in result["sessions"]:
                    print("%s\t%s\t%s\t%s" % (s.get("sessionId"), s.get("status"), s.get("origin"), s.get("path") or s.get("title") or ""))
            return 0
        if args.command == "close":
            result = close_session(args.session, destroy=not args.keep_window, exe=args.exe)
            if args.json:
                print(json.dumps({"ok": True, "value": result}, ensure_ascii=True, indent=2))
            else:
                print("已关闭会话: %s" % args.session)
            return 0
        if args.command == "extract":
            value = extract_project(args.path, exe=args.exe)
            if args.json:
                print(json.dumps({"ok": True, "value": value}, ensure_ascii=False, indent=2))
            else:
                _print_extract_summary(value)
            return 0
        if args.command == "report":
            report = project_review.review_project(args.path, lceda_exe=args.exe)
            if args.json:
                print(json.dumps({"ok": True, "result": report}, ensure_ascii=False, indent=2))
            else:
                _print_report(report)
            return 0
    except LcedaError as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=True))
        else:
            print("ERROR: " + str(exc), file=sys.stderr)
        return 2
    except project_review.ReviewError as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=True))
        else:
            print("ERROR: " + str(exc), file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
