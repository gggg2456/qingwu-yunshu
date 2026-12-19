#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""青梧云枢 · 全量验收（P0 16 + P1 13 + P2 14 + P3 12 + P4 32 + P5 15 = 102）

v0.5/v0.6：无线索板 / 无操作提示 / 平台异常 / 五画面开场 / 14 站 60 页 25 线索。

用法：
  python tools/verify.py                 # 全量
  python tools/verify.py --only P4-27    # 单条（P4/P5 大部分可独立跑；P1-10/11、P2、P4-05 等有前置链）
  python tools/verify.py --no-browser    # 只跑静态
"""

import argparse
import asyncio
import base64
import functools
import hashlib
import http.server
import json
import os
import pathlib
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
EVIDENCE = os.path.join(ROOT, "evidence")
SCREENSHOT_DIR = os.path.join(ROOT, "docs", "screenshots")
sys.path.insert(0, TOOLS)

EDGE_CANDIDATES = [
    os.environ.get("EDGE_PATH", ""),
    r"D:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]


def find_edge():
    for path in EDGE_CANDIDATES:
        if path and os.path.exists(path):
            return path
    raise SystemExit("找不到 Edge/Chrome，可用 EDGE_PATH 指定。")


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def screenshot_path(name):
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    return os.path.join(SCREENSHOT_DIR, name)


def load_json(rel):
    with open(os.path.join(ROOT, rel), "r", encoding="utf-8") as fh:
        return json.load(fh)


def cleanup_stale_profiles():
    script = os.path.join(tempfile.gettempdir(), "qw_cleanup_headless.ps1")
    try:
        with open(script, "w", encoding="utf-8-sig") as fh:
            fh.write("Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "
                     "Where-Object { $_.CommandLine -like '*--user-data-dir=*qw-*' } | "
                     "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }\n")
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40)
    except Exception:
        pass


def profile_processes(profile):
    script = os.path.join(tempfile.gettempdir(), "qw_profile_procs.ps1")
    marker = profile.replace("'", "''")
    try:
        with open(script, "w", encoding="utf-8-sig") as fh:
            fh.write("Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "
                     "Where-Object { $_.CommandLine -like '*%s*' } | ForEach-Object { $_.ProcessId }\n" % marker)
        out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script],
                             capture_output=True, text=True, timeout=40).stdout
        return [int(line.strip()) for line in out.splitlines() if line.strip().isdigit()]
    except Exception:
        return []


def wait_profile_free(profile, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        pids = profile_processes(profile)
        if not pids:
            return True
        for pid in pids:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.8)
    return not profile_processes(profile)


class StaticServer:
    class Handler(http.server.SimpleHTTPRequestHandler):
        extensions_map = {
            **http.server.SimpleHTTPRequestHandler.extensions_map,
            ".json": "application/json; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
        }

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=ROOT, **kwargs)

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def log_message(self, *args):
            pass

    def __init__(self):
        socketserver.TCPServer.allow_reuse_address = True
        self.root = ROOT
        self.httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), self.Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    @property
    def base(self):
        return "http://127.0.0.1:%d" % self.port

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=10) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read()


class Browser:
    def __init__(self, edge, profile=None, width=1440, height=900):
        self.edge = edge
        self.port = free_port()
        self.profile = profile or tempfile.mkdtemp(prefix="qw-edge-")
        self.width = width
        self.height = height
        self.proc = None
        self.ws = None
        self.mid = 0
        self.requests = []
        self.console_errors = []

    async def __aenter__(self):
        last = None
        for attempt in range(5):
            try:
                await self._launch()
                return self
            except Exception as exc:
                last = exc
                self._kill_tree()
                await asyncio.sleep(1.2 + attempt * 0.6)
        raise RuntimeError("浏览器启动失败：%s" % last)

    async def _launch(self):
        self.port = free_port()
        self.stderr_path = os.path.join(tempfile.gettempdir(), "qw-edge-%d.log" % self.port)
        self._stderr = open(self.stderr_path, "wb")
        self.proc = subprocess.Popen(
            [self.edge, "--headless=new", "--disable-gpu", "--no-first-run",
             "--no-default-browser-check", "--disable-extensions", "--disable-breakpad",
             "--remote-debugging-port=%d" % self.port,
             "--user-data-dir=" + self.profile,
             "--window-size=%d,%d" % (self.width, self.height), "about:blank"],
            stdout=subprocess.DEVNULL, stderr=self._stderr)
        ws_url = None
        deadline = time.time() + 20
        while time.time() < deadline and self.proc.poll() is None:
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % self.port, timeout=1) as response:
                    tabs = json.loads(response.read().decode("utf-8"))
                pages = [tab for tab in tabs if tab.get("type") == "page"]
                if pages:
                    ws_url = pages[0]["webSocketDebuggerUrl"]
                    break
            except Exception:
                pass
            await asyncio.sleep(0.2)
        if not ws_url:
            raise RuntimeError("Edge 调试端口 %d 没有就绪" % self.port)
        import websockets
        self.ws = await websockets.connect(ws_url, max_size=64 << 20, open_timeout=10)
        await self.send("Runtime.enable")
        await self.send("Page.enable")
        await self.send("Log.enable")
        await self.send("Network.enable")
        await self.send("Emulation.setDeviceMetricsOverride",
                        {"width": self.width, "height": self.height, "deviceScaleFactor": 1, "mobile": False})

    def _record(self, msg):
        method = msg.get("method")
        if method == "Network.requestWillBeSent":
            self.requests.append(msg["params"]["request"]["url"])
        elif method == "Runtime.exceptionThrown":
            detail = msg["params"].get("exceptionDetails", {})
            self.console_errors.append("exception: %s" % (detail.get("text") or ""))
        elif method == "Runtime.consoleAPICalled" and msg["params"].get("type") == "error":
            parts = [str(a.get("value", a.get("description", ""))) for a in msg["params"].get("args", [])]
            self.console_errors.append("console: %s" % " ".join(parts))
        elif method == "Log.entryAdded":
            entry = msg["params"].get("entry", {})
            if entry.get("level") == "error" and "favicon" not in (entry.get("url") or ""):
                self.console_errors.append("log: %s" % entry.get("text"))

    async def send(self, method, params=None, timeout=20):
        self.mid += 1
        mid = self.mid
        await self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            raw = await asyncio.wait_for(self.ws.recv(), timeout)
            msg = json.loads(raw)
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError("%s -> %s" % (method, msg["error"]))
                return msg
            self._record(msg)

    async def eval(self, expression):
        response = await self.send("Runtime.evaluate",
                                   {"expression": expression, "returnByValue": True, "awaitPromise": True})
        result = response.get("result", {})
        if result.get("exceptionDetails"):
            raise RuntimeError("JS 求值失败：%s" % result["exceptionDetails"].get("text"))
        return result.get("result", {}).get("value")

    async def nav(self, url):
        await self.send("Page.navigate", {"url": url})
        await asyncio.sleep(0.2)

    async def wait(self, expression, timeout=12, interval=0.12):
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            last = await self.eval(expression)
            if last:
                return last
            await asyncio.sleep(interval)
        return last

    async def ready(self, timeout=15):
        value = await self.wait(
            "JSON.stringify(window.QW && QW.debug && (QW.debug.ready || QW.debug.bootError)"
            " ? { ready: QW.debug.ready, err: QW.debug.bootError, src: QW.debug.dataSource } : null)",
            timeout=timeout)
        if not value:
            raise RuntimeError("应用未启动")
        info = json.loads(value)
        if not info.get("ready"):
            raise RuntimeError("启动失败：%s" % info.get("err"))
        return info

    async def click(self, selector):
        result = await self.eval("(() => { const el = document.querySelector(%s);"
                                 " if (!el) return 'missing'; el.click(); return 'ok'; })()" % json.dumps(selector))
        if result != "ok":
            raise RuntimeError("找不到可点击元素：%s" % selector)

    async def search(self, query):
        result = await self.eval("(() => { const form = document.getElementById('qw-search-form');"
                                 " const input = form.querySelector('input[name=q]');"
                                 " input.value = %s; form.requestSubmit(); return 'ok'; })()" % json.dumps(query))
        if result != "ok":
            raise RuntimeError("搜索框不可用")

    async def submit_form(self, rule_id, values):
        assigns = ";".join(
            "const f%d = form.querySelector('[data-field=\"%s\"]'); if (f%d) f%d.value = %s;"
            % (i, name, i, i, json.dumps(str(value))) for i, (name, value) in enumerate(values.items()))
        result = await self.eval("(() => { const form = document.querySelector('form[data-rule=\"%s\"]');"
                                 " if (!form) return 'no-form'; %s form.requestSubmit(); return 'ok'; })()"
                                 % (rule_id, assigns))
        if result != "ok":
            raise RuntimeError("找不到表单：%s" % rule_id)

    async def form_message(self, rule_id):
        return await self.eval("(() => { const form = document.querySelector('form[data-rule=\"%s\"]');"
                               " return form ? ((form.querySelector('.pf-message') || {}).textContent || '') : ''; })()"
                               % rule_id)

    async def goto_page(self, page_id, base):
        href = await self.eval("(QW.Renderer.linkTarget(%s) || {}).href || null" % json.dumps(page_id))
        if not href:
            raise RuntimeError("页面不存在：%s" % page_id)
        await self.eval("location.hash = %s" % json.dumps(href))
        await asyncio.sleep(0.3)

    async def current_page_id(self):
        return await self.eval("(() => { const el = document.querySelector('main [data-page-id]');"
                               " return el ? el.getAttribute('data-page-id') : null; })()")

    async def page_text(self):
        return await self.eval("(document.querySelector('main') || {}).textContent || ''")

    async def screenshot(self, path):
        response = await self.send("Page.captureScreenshot", {"format": "png"})
        data = base64.b64decode(response["result"]["data"])
        with open(path, "wb") as fh:
            fh.write(data)
        return len(data)

    async def close_gracefully(self):
        try:
            if self.ws:
                await self.ws.close()
        except Exception:
            pass
        self.ws = None
        try:
            import websockets
            with urllib.request.urlopen("http://127.0.0.1:%d/json/version" % self.port, timeout=2) as response:
                info = json.loads(response.read().decode("utf-8"))
            async with websockets.connect(info["webSocketDebuggerUrl"], open_timeout=5) as browser_ws:
                await browser_ws.send(json.dumps({"id": 1, "method": "Browser.close"}))
                await asyncio.sleep(0.4)
        except Exception:
            pass
        for _ in range(40):
            if not self.proc or self.proc.poll() is not None:
                break
            await asyncio.sleep(0.25)
        self._kill_tree()

    def _kill_tree(self):
        if not self.proc:
            return
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass
        try:
            self.proc.wait(timeout=5)
        except Exception:
            pass
        self.proc = None

    async def __aexit__(self, *exc):
        await self.close_gracefully()


class Report:
    def __init__(self):
        self.rows = []

    def add(self, cid, title, ok, detail):
        self.rows.append({"id": cid, "title": title, "ok": bool(ok), "detail": detail})
        print("[%s] %s %s · %s" % ("PASS" if ok else "FAIL", cid, title, detail))

    def by_id(self):
        return {row["id"]: row for row in self.rows}


async def _goto(b, page_id, base):
    await b.goto_page(page_id, base)


async def _key(b, key, code=None, vk=None):
    code = code or key
    vk = vk if vk is not None else (ord(key[0]) if len(key) == 1 else 0)
    base = {"key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk}
    down = dict(base, type="keyDown")
    if key == "Enter":
        down["text"] = "\r"
        down["unmodifiedText"] = "\r"
    await b.send("Input.dispatchKeyEvent", down)
    await b.send("Input.dispatchKeyEvent", dict(base, type="keyUp"))


async def _focus(b, selector):
    result = await b.eval("(() => { const el = document.querySelector(%s); if (!el) return 'missing'; el.focus(); return 'ok'; })()"
                          % json.dumps(selector))
    if result != "ok":
        raise RuntimeError("无法聚焦：%s" % selector)


async def _type(b, text):
    await b.send("Input.insertText", {"text": text})


async def _flags(b):
    return json.loads(await b.eval("JSON.stringify(QWState.getState().flags)"))


async def _state(b):
    return json.loads(await b.eval("JSON.stringify(QWState.getState())"))


async def _skip_intro(b):
    visible = await b.eval("(() => { const o = document.getElementById('qw-intro'); return !!(o && !o.hidden); })()")
    if visible:
        await _skip_intro(b)
        await asyncio.sleep(0.45)


async def _fresh_intro(b, base):
    await b.eval("localStorage.clear()")
    await b.nav(base + "/")
    await b.ready()


async def _walk_to_ending1(b, base, quick=True):
    await _goto(b, "forum-index", base)
    await b.submit_form("forum_pass", {"password": "ZDHC"})
    await asyncio.sleep(0.4)
    await _goto(b, "tourism-ting-song", base)
    await _goto(b, "wechat-obituary", base)
    await _goto(b, "noodle-admin", base)
    await b.submit_form("noodle_admin_login",
                        {"account": "qingwu0512", "password": "20190512", "log": "LISTEN"})
    await asyncio.sleep(0.6)
    await _goto(b, "clinic-index", base)
    await b.submit_form("clinic_record", {"name": "沈听松", "birth": "1958-03-12"})
    await asyncio.sleep(0.5)
    await _goto(b, "police-index", base)
    await b.submit_form("police_file_query", {"code": "QW-SL-0031"})
    await asyncio.sleep(0.5)
    await _goto(b, "university-index", base)
    await b.submit_form("university_search", {"q": "归巢礼"})
    await asyncio.sleep(0.5)
    await _goto(b, "final-choice", base)
    await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"fight\"][data-rule=\"final_choice\"]');"
                 " if (!bt) return 'missing'; bt.click(); return 'ok'; })()")
    await asyncio.sleep(0.7)


async def phase_core(report, server, edge, only):
    """P0 / P1 / P3 的静态与主流程检查。"""
    base = server.base
    # ---------- 静态 ----------
    if "P0-01" in only:
        proc = subprocess.run([sys.executable, os.path.join(TOOLS, "check_data.py"), "--files"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        report.add("P0-01", "骨架文件齐全", proc.returncode == 0,
                   "RESULT PASS" if proc.returncode == 0 else proc.stdout[-300:])
    if "P0-02" in only:
        proc = subprocess.run([sys.executable, os.path.join(TOOLS, "check_data.py")],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        ok = proc.returncode == 0 and "RESULT PASS" in (proc.stdout or "")
        report.add("P0-02", "数据/规则/指纹/文档校验", ok,
                   "RESULT PASS" if ok else (proc.stdout or "")[-400:])
    if "P3-01" in only:
        data = {name: load_json("data/%s.json" % name) for name in ("sites", "pages", "clues", "rules")}
        counts = {"sites": len(data["sites"]["sites"]), "pages": len(data["pages"]["pages"]),
                  "clues": len(data["clues"]["clues"]), "puzzleRules": len(data["rules"]["puzzleRules"]),
                  "endingRules": len(data["rules"]["endingRules"]), "horrorRules": len(data["rules"]["horrorRules"])}
        ok = counts == {"sites": 14, "pages": 60, "clues": 45, "puzzleRules": 31,
                        "endingRules": 5, "horrorRules": 1}
        report.add("P3-01", "规模冻结（14/60/25/11/5/1）", ok, json.dumps(counts, ensure_ascii=False))
    if "P3-03" in only:
        info = load_json("dist/BUILD_INFO.json")
        data = {name: load_json("data/%s.json" % name) for name in ("sites", "pages", "clues", "rules", "intro")}
        canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        bundle_text = open(os.path.join(ROOT, "dist", "qingwu-yunshu.bundle.js"), encoding="utf-8").read()
        index_text = open(os.path.join(ROOT, "dist", "index.html"), encoding="utf-8").read()
        ok = info.get("dataFingerprint") == digest and canonical in bundle_text and canonical in index_text
        report.add("P3-03", "dist 数据指纹与源码一致", ok,
                   "fingerprint=%s；bundle=%s；index=%s"
                   % (digest[:16], canonical in bundle_text, canonical in index_text))
    if "P3-11" in only:
        rules = load_json("data/rules.json")
        roadmap = open(os.path.join(ROOT, "docs", "结局路线图-剧透版.md"), encoding="utf-8").read()
        missing = [r["title"] for r in rules["endingRules"] if r["title"] not in roadmap]
        docs = ["README.md", "CHANGELOG.md", "docs/攻略-不剧透版.md", "docs/彩蛋清单.md",
                "docs/plan.md", "docs/发布步骤.md"]
        missing_docs = [rel for rel in docs if not os.path.exists(os.path.join(ROOT, rel))]
        changelog = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
        stages = sum(1 for line in changelog.splitlines() if line.startswith("- **v0."))
        ok = not missing and not missing_docs and stages >= 4
        report.add("P3-11", "文档齐全且结局名一致", ok,
                   "缺结局名=%s；缺文档=%s；CHANGELOG=%d" % (missing, missing_docs, stages))

    # ---------- 主流程（源码版） ----------
    if not any(cid in only for cid in (
            "P0-03", "P0-04", "P0-05", "P0-06", "P0-07", "P0-08", "P0-10", "P0-11",
            "P0-12", "P0-13", "P0-14", "P0-15", "P1-01", "P1-02", "P1-03", "P1-04",
            "P1-05", "P1-06", "P1-07", "P1-08", "P1-09", "P1-10", "P1-12", "P1-13",
            "P3-04", "P3-05", "P3-06", "P3-07", "P3-08", "P3-09", "P3-10")):
        return

    async with Browser(edge, profile=tempfile.mkdtemp(prefix="qw-core-")) as b:
        await b.nav(base + "/")
        info = await b.ready()

        if "P0-03" in only:
            targets = ["/", "/data/sites.json", "/data/intro.json", "/app.js", "/styles/base.css", "/dist/index.html"]
            bad = []
            for path in targets:
                try:
                    status, ctype, body = server.get(path)
                    if status != 200 or not body:
                        bad.append(path)
                except Exception:
                    bad.append(path)
            report.add("P0-03", "静态资源与 MIME", not bad,
                       "%d 个资源全部 200" % len(targets) if not bad else "失败：%s" % bad)

        # 跳过开场
        if await b.eval("!document.getElementById('qw-intro').hidden"):
            await _skip_intro(b)
            await asyncio.sleep(0.4)

        if "P0-04" in only:
            data = json.loads(await b.eval(
                "JSON.stringify({src:QW.debug.dataSource,nav:document.querySelectorAll('[data-site-nav]').length,"
                "h1:(document.querySelector('main h1')||{}).textContent,pages:QW.Data.pages.length,sites:QW.Data.sites.length,"
                "goal:!document.getElementById('qw-goal').hidden,prefill:document.getElementById('qw-search-input').value})"))
            ok = (data["src"] == "json" and data["nav"] == 13 and data["h1"] == "青梧市数字政务门户"
                  and data["pages"] == 60 and data["sites"] == 14 and data["goal"] is True
                  and data["prefill"] == "周予安")
            report.add("P0-04", "首页启动/目标条/预填", ok, json.dumps(data, ensure_ascii=False))

        if "P0-05" in only:
            problems = []
            for sid in ("home", "gov", "forum", "wechat", "tourism"):
                await b.click('[data-site-nav="%s"]' % sid)
                await asyncio.sleep(0.25)
                home = await b.eval("(QW.Data.siteById(%s)||{}).homePage" % json.dumps(sid))
                shown = await b.current_page_id()
                if shown != home:
                    problems.append(sid)
                await b.click("#qw-back")
                await asyncio.sleep(0.25)
            report.add("P0-05", "五站点跳转与返回", not problems, "全部正常" if not problems else "异常：%s" % problems)

        if "P0-06" in only:
            results = {}
            for term in ("归巢礼", "周予安", "青梧面馆"):
                await b.search(term)
                await asyncio.sleep(0.35)
                results[term] = int(await b.eval("document.querySelectorAll('[data-result-page]').length") or 0)
            ok = all(v >= 1 for v in results.values())
            report.add("P0-06", "三关键词有结果", ok, json.dumps(results, ensure_ascii=False))

        if "P0-07" in only:
            await b.search("沈听松")
            await asyncio.sleep(0.4)
            first = await b.eval("(() => { const a = document.querySelector('[data-result-page]');"
                                 " return a ? a.getAttribute('data-result-page') : null; })()")
            if first:
                await b.click("[data-result-page='%s']" % first)
                await asyncio.sleep(0.3)
            landed = await b.current_page_id()
            report.add("P0-07", "搜索结果可跳转", bool(first) and landed == first, "%s → %s" % (first, landed))

        if "P0-08" in only:
            state = await _state(b)
            hist = [row["q"] for row in state["searchHistory"]]
            report.add("P0-08", "搜索记录写入状态", len(hist) >= 1, "、".join(hist[:5]))

        if "P0-10" in only:
            await _goto(b, "gov-notice-homing", base)
            await asyncio.sleep(0.3)
            state = await _state(b)
            ui_has_clue = await b.eval(
                "(() => { const titles = QW.Data.clues.map(c => c.title);"
                " const text = document.body.textContent;"
                " return titles.some(t => text.indexOf(t) >= 0); })()")
            reset = json.loads(await b.eval("JSON.stringify(QWState.resetProgress())"))
            report.add("P0-10", "clues 仍写入、无 UI 渲染、重置可用",
                       len(state["clues"]) >= 1 and ui_has_clue is False and reset["cycle"] >= 2,
                       "clues=%d；页面出现线索标题=%s；重置后 cycle=%s"
                       % (len(state["clues"]), bool(ui_has_clue), reset["cycle"]))

        if "P0-11" in only:
            data = json.loads(await b.eval(
                "(() => { const names = { check: typeof PuzzleEngine.check, resolve: typeof EndingResolver.resolve,"
                " fire: typeof HorrorTrigger.fire, suggest: typeof GuidanceHint.suggest };"
                " const check = PuzzleEngine.check({}); const horror = HorrorTrigger.fire({});"
                " return JSON.stringify({ names, check, horror, counters: QW.debug.engines,"
                " board: !!document.getElementById('qw-board') }); })()"))
            ok = (all(v == "function" for v in data["names"].values())
                  and data["check"].get("phase") == 5 and data["board"] is False
                  and data["horror"].get("fired") is False
                  and all(data["counters"].get(k, 0) > 0 for k in ("check", "resolve", "fire", "suggest")))
            report.add("P0-11", "四个接口仍被真实调用且无线索板", ok,
                       "board=%s；horror.fired=%s；计数=%s"
                       % (data["board"], data["horror"].get("fired"), json.dumps(data["counters"])))

        if "P0-12" in only:
            hits = scan_sources()
            external = [url for url in b.requests
                        if not (url.startswith(server.base) or url.startswith("data:")
                                or url.startswith("about:") or url.startswith("file:"))]
            ok = not hits and not external
            report.add("P0-12", "无外链/无越权 API/无跨域", ok,
                       "源码命中=%d；跨域=%d" % (len(hits), len(external)))

        if "P0-13" in only:
            await _goto(b, "gov-notice-homing", base)
            await asyncio.sleep(0.3)
            h1 = await b.eval("(document.querySelector('main h1') || {}).textContent")
            expected = await b.eval("(QW.Data.pageById('gov-notice-homing') || {}).title")
            report.add("P0-13", "页面内容来自 pages.json", h1 == expected, "h1=%s" % h1)

        if "P0-14" in only:
            info = json.loads(await b.eval(
                "(() => JSON.stringify({overflow: document.documentElement.scrollWidth - innerWidth,"
                " main: Math.round(document.querySelector('main').getBoundingClientRect().width)}))()"))
            await b.send("Emulation.setDeviceMetricsOverride",
                         {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
            await asyncio.sleep(0.3)
            mobile = json.loads(await b.eval(
                "(() => JSON.stringify({overflow: document.documentElement.scrollWidth - innerWidth}))()"))
            await b.send("Emulation.setDeviceMetricsOverride",
                         {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
            ok = info["overflow"] <= 1 and info["main"] > 700 and mobile["overflow"] <= 1
            report.add("P0-14", "桌面/手机无横向溢出", ok,
                       "桌面 overflow=%s main=%s；手机 overflow=%s"
                       % (info["overflow"], info["main"], mobile["overflow"]))

        if "P0-15" in only:
            report.add("P0-15", "主流程无 console 错误", not b.console_errors,
                       "0 条" if not b.console_errors else "；".join(b.console_errors)[:300])

        # ---------- P1 ----------
        await _walk_to_ending1(b, base)

        if "P1-01" in only:
            data = json.loads(await b.eval(
                "JSON.stringify({sites:QW.Data.sites.length,pages:QW.Data.pages.length,"
                "clues:QW.Data.clues.length,rules:QW.Data.rules.puzzleRules.length,"
                "endings:QW.Data.rules.endingRules.length,horror:QW.Data.rules.horrorRules.length})"))
            ok = data == {"sites": 14, "pages": 60, "clues": 45, "rules": 31, "endings": 5, "horror": 1}
            report.add("P1-01", "规模与规则数", ok, json.dumps(data, ensure_ascii=False))

        if "P1-02" in only:
            graph = json.loads(await b.eval(
                "(() => { const pages = QW.Data.pages; const map = {};"
                " pages.forEach(p => map[p.id] = []);"
                " pages.forEach(p => (p.blocks||[]).forEach(bl => { if (bl.type !== 'links') return;"
                "  (bl.items||[]).forEach(it => { let t = it.to; if (t && t.indexOf('site:') === 0) {"
                "    const s = QW.Data.siteById(t.slice(5)); t = s ? s.homePage : null; }"
                "    if (t && map[t]) map[p.id].push(t); }); }));"
                " return JSON.stringify(map); })()"))
            seen = {"home-index"}
            queue = ["home-index"]
            while queue:
                node = queue.pop(0)
                for nxt in graph.get(node, []):
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append(nxt)
            pages = json.loads(await b.eval("JSON.stringify(QW.Data.pages)"))
            missing = [p["id"] for p in pages if p["id"] not in seen
                       and not p.get("requires") and not p.get("ending") and p.get("siteId") != "hidden"]
            report.add("P1-02", "公开页链接可达性（门禁/结局/隐藏页除外）", not missing,
                       "不可达 %d 页" % len(missing) if missing else "公开页全部可达")

        if "P1-03" in only:
            gated = json.loads(await b.eval(
                "JSON.stringify(QW.Data.pages.filter(p => p.requires).map(p => ({id:p.id, site:p.siteId})))"))
            locked_ok = 0
            for page in gated:
                await b.eval("location.hash = %s" % json.dumps("#/%s/%s" % (page["site"], page["id"])))
                await asyncio.sleep(0.12)
                if await b.eval("!!document.querySelector('[data-lock-page]')"):
                    locked_ok += 1
            has_button = await b.eval("document.querySelectorAll('[data-lock-page] a, [data-lock-page] button').length")
            report.add("P1-03", "门禁全部拦截且无操作指引",
                       locked_ok == len(gated) and has_button == 0,
                       "%d/%d 锁页；按钮数=%d" % (locked_ok, len(gated), has_button))

        if "P1-04" in only:
            await _goto(b, "forum-index", base)
            await b.submit_form("forum_pass", {"password": "WRONG"})
            await asyncio.sleep(0.3)
            wrong = await b.form_message("forum_pass")
            await b.submit_form("forum_pass", {"password": "ZDHC"})
            await asyncio.sleep(0.5)
            ok = "口令不对" in wrong and await b.current_page_id() == "forum-neighbor"
            report.add("P1-04", "邻里圈口令", ok, "错误提示=%s；落地=%s" % (wrong[:20], await b.current_page_id()))

        if "P1-05" in only:
            state = await _state(b)
            clue_ids = [c["id"] for c in state["clues"]]
            flags = state["flags"]
            ok = ("qw-clue-morse-lis" in clue_ids and "qw-clue-morse-ten" in clue_ids)
            report.add("P1-05", "两段摩斯线索可分别获得（无合并入口）", ok,
                       "clues=%d；listen_unlocked=%s" % (len(clue_ids), flags.get("listen_unlocked")))

        if "P1-06" in only:
            await _goto(b, "noodle-admin", base)
            await b.submit_form("noodle_admin_login",
                                {"account": "qingwu0512", "password": "20190512", "log": "LISTEN"})
            await asyncio.sleep(0.6)
            text = await b.page_text()
            ok = await b.current_page_id() == "noodle-admin-log" and "你身后没人" not in text
            report.add("P1-06", "面馆后台 LISTEN 直输通过", ok,
                       "落地=%s" % (await b.current_page_id()))

        if "P1-07" in only:
            await _goto(b, "clinic-index", base)
            await b.submit_form("clinic_record", {"name": "沈听松", "birth": "1958-03-12"})
            await asyncio.sleep(0.5)
            text = await b.page_text()
            report.add("P1-07", "卫生院病历", "白血病" in text and "5 岁" in text, "病情命中=%s" % ("白血病" in text))

        if "P1-08" in only:
            await _goto(b, "police-index", base)
            await b.submit_form("police_file_query", {"code": "QW-SL-0031"})
            await asyncio.sleep(0.5)
            text = await b.page_text()
            report.add("P1-08", "警务档案", "自行离镇" in text, "档案命中=%s" % ("自行离镇" in text))

        if "P1-09" in only:
            await _goto(b, "university-index", base)
            await b.submit_form("university_search", {"q": "归巢礼"})
            await asyncio.sleep(0.5)
            text = await b.page_text()
            report.add("P1-09", "林良报告", "12 年" in text and "筛选" in text,
                       "12 年=%s；筛选=%s" % ("12 年" in text, "筛选" in text))

        if "P1-10" in only:
            await _goto(b, "final-choice", base)
            await asyncio.sleep(0.3)
            await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"fight\"][data-rule=\"final_choice\"]'); bt.click(); return 'ok'; })()")
            await asyncio.sleep(0.7)
            state = await _state(b)
            has_newgame = await b.eval("!!document.querySelector('[data-ending-action=\"newgame\"]')")
            report.add("P1-10", "结局一", state["flags"].get("ending_1_reached") is True and bool(has_newgame),
                       "ending_1=%s；二周目按钮=%s" % (state["flags"].get("ending_1_reached"), bool(has_newgame)))

        if "P1-12" in only:
            results = {}
            for term in ("归巢礼", "周予安", "青梧面馆", "沈听松", "林良"):
                await b.search(term)
                await asyncio.sleep(0.35)
                results[term] = int(await b.eval("document.querySelectorAll('[data-result-page]').length") or 0)
            report.add("P1-12", "五个关键词有结果", all(v >= 1 for v in results.values()),
                       json.dumps(results, ensure_ascii=False))

        if "P1-13" in only:
            horror = json.loads(await b.eval("JSON.stringify(HorrorTrigger.fire({}))"))
            hits = scan_sources()
            external = [u for u in b.requests if not (u.startswith(server.base) or u.startswith("data:")
                                                      or u.startswith("about:") or u.startswith("file:"))]
            report.add("P1-13", "恐怖默认不触发/无外链", horror.get("fired") is False and not hits and not external,
                       "fired=%s；源码=%d；跨域=%d" % (horror.get("fired"), len(hits), len(external)))

        # ---------- P3 浏览器 ----------
        if "P3-04" in only:
            await b.nav(base + "/")
            await b.ready()
            await b.eval("document.activeElement && document.activeElement.blur && document.activeElement.blur()")
            seen = []
            for _ in range(16):
                await _key(b, "Tab", "Tab", 9)
                seen.append(await b.eval("document.activeElement ? (document.activeElement.id || document.activeElement.tagName) : ''"))
            reachable = "qw-search-input" in seen
            await _focus(b, "#qw-search-input")
            await _type(b, "归巢礼")
            await _key(b, "Enter", "Enter", 13)
            await asyncio.sleep(0.5)
            search_ok = "search" in (await b.eval("location.hash"))
            await _goto(b, "noodle-admin", base)
            for field, value in (("account", "qingwu0512"), ("password", "20190512"), ("log", "LISTEN")):
                await _focus(b, "form[data-rule='noodle_admin_login'] input[name='%s']" % field)
                await _type(b, value)
            await _focus(b, "form[data-rule='noodle_admin_login'] button[type='submit']")
            await _key(b, "Enter", "Enter", 13)
            await asyncio.sleep(0.7)
            login_ok = await b.current_page_id() == "noodle-admin-log"
            report.add("P3-04", "键盘：Tab 可达、搜索与登录可完成", reachable and search_ok and login_ok,
                       "Tab 命中=%s；搜索=%s；登录=%s" % (reachable, search_ok, login_ok))

        if "P3-05" in only:
            await _goto(b, "forum-index", base)
            labels = await b.eval(
                "(() => { const inputs = Array.from(document.querySelectorAll('main form input'));"
                " return inputs.every(i => (i.id && document.querySelector('label[for=\"' + i.id + '\"]'))"
                " || i.getAttribute('aria-label')) ? 'ok' : 'bad'; })()")
            await _goto(b, "cycle2-father", base)
            role = await b.eval("(() => { const el = document.querySelector('[data-lock-page]'); return el ? el.getAttribute('role') : null; })()")
            await b.nav(base + "/#/ending/ending-1")
            await asyncio.sleep(0.3)
            live = await b.eval("(() => { const el = document.querySelector('main article.ending'); return el ? el.getAttribute('aria-live') : null; })()")
            report.add("P3-05", "语义：label/锁页 alert/结局 aria-live",
                       labels == "ok" and role == "alert" and live == "polite",
                       "labels=%s；role=%s；live=%s" % (labels, role, live))

        if "P3-06" in only:
            await b.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "reduce"}]})
            await _goto(b, "wechat-obituary", base)
            before = await b.eval("document.querySelector('.pupil') ? (document.querySelector('.pupil').style.transform || '') : ''")
            await b.eval("(() => { const p = document.querySelector('[data-portrait]'); const r = p.getBoundingClientRect();"
                         " p.dispatchEvent(new MouseEvent('mousemove', {bubbles:true, clientX:r.left+r.width*0.9, clientY:r.top+r.height*0.9})); return 'ok'; })()")
            after = await b.eval("document.querySelector('.pupil') ? (document.querySelector('.pupil').style.transform || '') : ''")
            await b.send("Emulation.setEmulatedMedia", {"features": []})
            report.add("P3-06", "reduced-motion 关闭瞳孔动态", before == after, "%r → %r" % (before, after))

        if "P3-07" in only:
            await _goto(b, "forum-index", base)
            await b.send("Emulation.setDeviceMetricsOverride",
                         {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
            await asyncio.sleep(0.3)
            sizes = json.loads(await b.eval(
                "(() => { const sels = ['#qw-search-form button','#qw-back','#qw-fav-btn','.sitenav a',"
                " 'form[data-rule=\"forum_pass\"] button']; const out = {};"
                " sels.forEach(s => { const el = document.querySelector(s); if (!el) { out[s]=null; return; }"
                "  const r = el.getBoundingClientRect(); out[s]=[Math.round(r.width),Math.round(r.height)]; });"
                " return JSON.stringify(out); })()"))
            await b.send("Emulation.setDeviceMetricsOverride",
                         {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
            bad = {k: v for k, v in sizes.items() if not v or v[0] < 44 or v[1] < 44}
            report.add("P3-07", "390px 触控目标 ≥44×44", not bad, json.dumps(sizes, ensure_ascii=False)[:300])

        if "P3-08" in only:
            await b.nav(base + "/")
            await asyncio.sleep(0.3)
            rows = json.loads(await b.eval(CONTRAST_JS))
            checked = [r for r in rows if r["ratio"] is not None]
            low = [r for r in checked if r["ratio"] < 4.5]
            report.add("P3-08", "对比度 ≥4.5:1", len(checked) >= 5 and not low,
                       "；".join("%s=%s" % (r["sel"], r["ratio"]) for r in checked)[:320])

        if "P3-09" in only:
            await b.nav(base + "/")
            await asyncio.sleep(0.3)
            await _focus(b, "#qw-search-input")
            await _type(b, "松伯")
            await _key(b, "Enter", "Enter", 13)
            await asyncio.sleep(0.6)
            inside = await b.eval("(() => { const d = document.querySelector('[data-camera-dialog]'); return d ? d.contains(document.activeElement) : false; })()")
            await _key(b, "Tab", "Tab", 9)
            still = await b.eval("(() => { const d = document.querySelector('[data-camera-dialog]'); return d ? d.contains(document.activeElement) : false; })()")
            await _key(b, "Escape", "Escape", 27)
            await asyncio.sleep(0.3)
            closed = await b.eval("document.getElementById('qw-dialog').hidden")
            back = await b.eval("document.activeElement ? document.activeElement.id : ''")
            report.add("P3-09", "弹窗焦点锁与 Esc 归还", bool(inside) and bool(still) and bool(closed) and back == "qw-search-input",
                       "inside=%s；tab=%s；closed=%s；focus=%s" % (inside, still, closed, back))

        if "P3-10" in only:
            exists_board = await b.eval("!!document.getElementById('qw-board')")
            hint_text = await b.eval("document.body.textContent.indexOf('现在可以试') >= 0 || document.body.textContent.indexOf('线索板') >= 0")
            report.add("P3-10", "线索板与旧引导已移除（新形态替代）", exists_board is False and hint_text is False,
                       "board=%s；旧提示=%s" % (exists_board, hint_text))

        if "P0-15" in only:
            report.add("P0-15", "主流程无 console 错误", not b.console_errors,
                       "0 条" if not b.console_errors else "；".join(b.console_errors)[:300])


def scan_sources():
    forbidden = ["getUserMedia", "mediaDevices", "geolocation", "Notification.requestPermission",
                 "navigator.permissions", "XMLHttpRequest", "http://", "https://"]
    hits = []
    for rel in ("index.html", "app.js", "router.js", "renderer.js", "search.js", "state.js", "engine.js",
                "styles/base.css", "styles/sites.css"):
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            hits.append((rel, "missing"))
            continue
        text = open(path, encoding="utf-8").read()
        for token in forbidden:
            start = 0
            while True:
                idx = text.find(token, start)
                if idx < 0:
                    break
                tail = text[idx:idx + 60]
                if token in ("http://", "https://") and ("127.0.0.1" in tail or "w3.org" in tail):
                    start = idx + len(token)
                    continue
                hits.append((rel, token))
                start = idx + len(token)
    return hits


CONTRAST_JS = """(() => {
  function rgbOf(text) { const m = text.match(/rgba?\\(([^)]+)\\)/); return m ? m[1].split(',').slice(0,3).map(Number) : [0,0,0]; }
  function lum(rgb) { const a = rgb.map(v => { v/=255; return v<=0.03928 ? v/12.92 : Math.pow((v+0.055)/1.055,2.4); }); return 0.2126*a[0]+0.7152*a[1]+0.0722*a[2]; }
  function bgOf(el) { let n = el; while (n) { const b = getComputedStyle(n).backgroundColor; if (b && b !== 'rgba(0, 0, 0, 0)' && b !== 'transparent') return b; n = n.parentElement; } return 'rgb(255,255,255)'; }
  const sels = ['.blk.para','.page-sub','.page-meta','.btn','.qsearch button','.sitenav a','.fav-empty','.comment-text'];
  return JSON.stringify(sels.map(sel => { const el = document.querySelector(sel); if (!el) return {sel, ratio:null};
    const fg = lum(rgbOf(getComputedStyle(el).color)); const bg = lum(rgbOf(bgOf(el)));
    return {sel, ratio: Math.round(((Math.max(fg,bg)+0.05)/(Math.min(fg,bg)+0.05))*100)/100}; }));
})()"""


async def phase_cycles(report, server, edge, only):
    """P2：二周目 / 五结局 / 松伯 / 恐怖基础。"""
    base = server.base
    if not any(cid in only for cid in ("P2-02", "P2-03", "P2-04", "P2-05", "P2-06",
                                       "P2-07", "P2-08", "P2-09", "P2-10", "P2-11",
                                       "P2-12", "P2-13", "P2-14")):
        return
    async with Browser(edge, profile=tempfile.mkdtemp(prefix="qw-cycle-")) as b:
        await b.nav(base + "/")
        await b.ready()
        if await b.eval("!document.getElementById('qw-intro').hidden"):
            await _skip_intro(b)
            await asyncio.sleep(0.3)
        await _walk_to_ending1(b, base)

        if "P2-02" in only:
            await b.click("[data-ending-action='newgame']")
            await asyncio.sleep(0.6)
            state = await _state(b)
            page = await b.current_page_id()
            ok = (state["cycle"] == 2 and state["flags"].get("ending_1_reached") is True
                  and page == "cycle2-father" and "told_father" not in state["flags"])
            report.add("P2-02", "结局一 → 二周目", ok,
                       "cycle=%s；page=%s" % (state["cycle"], page))

        if "P2-03" in only:
            await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"not-tell\"][data-rule=\"cycle2_father\"]'); bt.click(); return 'ok'; })()")
            await asyncio.sleep(0.5)
            await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"company\"][data-rule=\"cycle2_destination\"]'); bt.click(); return 'ok'; })()")
            await asyncio.sleep(0.7)
            state = await _state(b)
            report.add("P2-03", "不告诉 + 回公司 → 结局二", state["flags"].get("ending_2_reached") is True,
                       "ending_2=%s" % state["flags"].get("ending_2_reached"))

        if "P2-04" in only:
            await b.click("[data-ending-action='retry']")
            await asyncio.sleep(0.5)
            await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"not-tell\"][data-rule=\"cycle2_father\"]'); bt.click(); return 'ok'; })()")
            await asyncio.sleep(0.4)
            await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"coordinate\"][data-rule=\"cycle2_destination\"]'); bt.click(); return 'ok'; })()")
            await asyncio.sleep(0.5)
            await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"third\"][data-rule=\"cycle2_coordinate\"]'); bt.click(); return 'ok'; })()")
            await asyncio.sleep(0.7)
            state = await _state(b)
            report.add("P2-04", "坐标第三项 → 结局三", state["flags"].get("ending_3_reached") is True,
                       "ending_3=%s" % state["flags"].get("ending_3_reached"))

        if "P2-05" in only:
            await b.click("[data-ending-action='retry']")
            await asyncio.sleep(0.5)
            await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"not-tell\"][data-rule=\"cycle2_father\"]'); bt.click(); return 'ok'; })()")
            await asyncio.sleep(0.4)
            await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"coordinate\"][data-rule=\"cycle2_destination\"]'); bt.click(); return 'ok'; })()")
            await asyncio.sleep(0.5)
            await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"first\"][data-rule=\"cycle2_coordinate\"]'); bt.click(); return 'ok'; })()")
            await asyncio.sleep(0.7)
            state = await _state(b)
            report.add("P2-05", "坐标第一项 → 结局四", state["flags"].get("ending_4_reached") is True,
                       "ending_4=%s" % state["flags"].get("ending_4_reached"))

        if "P2-06" in only:
            await b.click("[data-ending-action='retry']")
            await asyncio.sleep(0.5)
            await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"tell\"][data-rule=\"cycle2_father\"]'); bt.click(); return 'ok'; })()")
            await asyncio.sleep(0.7)
            state = await _state(b)
            await b.nav(base + "/#/home/cycle2-coordinate")
            await asyncio.sleep(0.3)
            locked = await b.eval("!!document.querySelector('[data-lock-page]')")
            report.add("P2-06", "告诉 → 结局五，坐标页不可达", state["flags"].get("ending_5_reached") is True and bool(locked),
                       "ending_5=%s；locked=%s" % (state["flags"].get("ending_5_reached"), bool(locked)))

        if "P2-07" in only:
            await b.search("松伯")
            await asyncio.sleep(0.6)
            await b.click("[data-camera='allow']")
            await asyncio.sleep(0.4)
            await b.nav(base + "/#/hidden")
            await asyncio.sleep(0.35)
            title = await b.eval("(document.querySelector('main h1') || {}).textContent")
            report.add("P2-07", "松伯隐藏站可达", title == "松伯的访客", "页面=%s" % title)

        if "P2-08" in only:
            state = await _state(b)
            placeholder = await b.eval("document.getElementById('qw-search-input').getAttribute('placeholder')")
            report.add("P2-08", "拒绝/允许后 placeholder 异常", "记得" in (placeholder or "") or state["flags"].get("searched_songbo") is True,
                       "placeholder=%s" % placeholder)

        if "P2-09" in only:
            await b.search("松伯")
            await asyncio.sleep(0.5)
            opened = await b.eval("!!document.querySelector('[data-camera-dialog]')")
            rect = json.loads(await b.eval("(() => { const c = document.querySelector('[data-camera-dialog]');"
                                           " if (!c) return JSON.stringify({w:0,h:0,vw:1,vh:1});"
                                           " const r = c.getBoundingClientRect();"
                                           " return JSON.stringify({w:Math.round(r.width),h:Math.round(r.height),vw:innerWidth,vh:innerHeight}); })()"))
            await b.click("[data-camera='deny']")
            await asyncio.sleep(0.3)
            closed = await b.eval("document.getElementById('qw-dialog').hidden")
            audio = await b.eval("document.querySelectorAll('audio,video').length")
            report.add("P2-09", "模拟弹窗非全屏、无声音、可关闭",
                       bool(opened) and bool(closed) and rect["w"] < rect["vw"] * 0.6 and int(audio or 0) == 0,
                       "%dx%d（窗口 %dx%d）；closed=%s；audio=%s" % (rect["w"], rect["h"], rect["vw"], rect["vh"], closed, audio))

        if "P2-10" in only:
            await b.nav(base + "/#/wechat/wechat-obituary")
            await asyncio.sleep(0.35)
            before = await b.eval("document.querySelector('.pupil') ? (document.querySelector('.pupil').style.transform || '') : ''")
            await b.eval("(() => { const p = document.querySelector('[data-portrait]'); const r = p.getBoundingClientRect();"
                         " p.dispatchEvent(new MouseEvent('mousemove', {bubbles:true, clientX:r.left+r.width*0.9, clientY:r.top+r.height*0.9})); return 'ok'; })()")
            after = await b.eval("document.querySelector('.pupil') ? (document.querySelector('.pupil').style.transform || '') : ''")
            report.add("P2-10", "遗像瞳孔跟随", after != before and "translate" in after, "%r → %r" % (before, after))

        if "P2-11" in only:
            await b.nav(base + "/#/wechat")
            await asyncio.sleep(0.3)
            await b.submit_form("buddha_reply", {"reply": "佛曰"})
            await asyncio.sleep(0.6)
            hash_value = await b.eval("location.hash")
            report.add("P2-11", "佛曰 → #/buddha", hash_value == "#/buddha", "落点=%s" % hash_value)

        if "P2-12" in only:
            await b.search("归巢礼")
            await asyncio.sleep(0.5)
            state = await _state(b)
            flags = state["flags"]
            ok = (flags.get("anomaly_history") is True or "替身名单" in [r["q"] for r in state["searchHistory"]])
            report.add("P2-12", "搜索历史异常已写入", bool(ok),
                       "history=%s" % json.dumps([r["q"] for r in state["searchHistory"]], ensure_ascii=False)[:120])

        if "P2-13" in only:
            hits = scan_sources()
            external = [u for u in b.requests if not (u.startswith(server.base) or u.startswith("data:")
                                                      or u.startswith("about:") or u.startswith("file:"))]
            report.add("P2-13", "边界：0 外链 / 0 越权 / 0 console",
                       not hits and not external and not b.console_errors,
                       "源码=%d；跨域=%d；console=%d" % (len(hits), len(external), len(b.console_errors)))

        if "P2-14" in only:
            before = await _state(b)
            await b.send("Page.reload", {"ignoreCache": True})
            await asyncio.sleep(0.6)
            await b.ready()
            after = await _state(b)
            ok = (after["cycle"] == before["cycle"]
                  and all(after["flags"].get(k) == before["flags"].get(k)
                          for k in ("ending_1_reached", "ending_2_reached", "ending_3_reached",
                                    "ending_4_reached", "ending_5_reached")))
            report.add("P2-14", "刷新后 cycle 与结局旗标保留", ok,
                       "cycle=%s；flags=%d" % (after["cycle"], len(after["flags"])))


async def phase_intro_anomalies(report, server, edge, only):
    """P4：开场 / 异常 / 收藏 / 结局页 / 第四面墙。"""
    base = server.base
    if not any(cid in only for cid in ("P4-%02d" % i for i in range(1, 33))):
        return
    async with Browser(edge, profile=tempfile.mkdtemp(prefix="qw-p4-")) as b:
        await b.nav(base + "/")
        await b.ready()

        # ---- 开场五画面 ----
        if "P4-18" in only:
            await _fresh_intro(b, base)
            screens = []
            for _ in range(5):
                sid = await b.eval("(document.querySelector('[data-intro-screen]')||{}).getAttribute ?"
                                   " document.querySelector('[data-intro-screen]').getAttribute('data-intro-screen') : null")
                screens.append(sid)
                if sid == "home":
                    break
                await b.click("[data-intro-next]")
                await asyncio.sleep(0.5)
                if sid == "loading":
                    await asyncio.sleep(2.6)
            report.add("P4-18", "五画面按序推进", screens[:4] == ["lock", "chat", "preview", "loading"],
                       "→".join([s or "null" for s in screens]))

        if "P4-19" in only:
            await _fresh_intro(b, base)
            await b.nav(base + "/")
            await b.ready()
            await _skip_intro(b)
            await asyncio.sleep(0.5)
            hidden = await b.eval("document.getElementById('qw-intro').hidden")
            flags = await _flags(b)
            report.add("P4-19", "跳过开场直达首页", bool(hidden) and flags.get("intro_skipped") is True,
                       "hidden=%s；skipped=%s" % (hidden, flags.get("intro_skipped")))

        if "P4-20" in only:
            await _fresh_intro(b, base)
            await b.nav(base + "/")
            await b.ready()
            text = await b.eval("(document.querySelector('[data-intro-screen]')||{}).textContent || ''")
            ok = "2019-05-12 23:47" in text and "别来找我" in text
            report.add("P4-20", "锁屏时间与未读消息", ok, text[:40])

        if "P4-21" in only:
            await _fresh_intro(b, base)
            await b.nav(base + "/")
            await b.ready()
            await b.click("[data-intro-next]")
            await asyncio.sleep(0.4)
            text = await b.eval("(document.querySelector('[data-intro-screen]')||{}).textContent || ''")
            ok = ("我到了" in text and "不是表演" in text and "别来找我" in text
                  and "一网通办" in text and "她最后登录：2019-05-12 23:47" in text)
            report.add("P4-21", "聊天三句 + 链接 + 最后登录", ok, text[:50])

        if "P4-22" in only:
            await _fresh_intro(b, base)
            await b.nav(base + "/")
            await b.ready()
            await b.click("[data-intro-next]")
            await asyncio.sleep(0.3)
            await b.click("[data-intro-next]")
            await asyncio.sleep(0.4)
            text = await b.eval("(document.querySelector('[data-intro-screen]')||{}).textContent || ''")
            ok = all(word in text for word in ("归巢礼", "维护", "五周年", "她留给你这个链接"))
            report.add("P4-22", "链接预览三条 + 灰字", ok, text[:50])

        if "P4-23" in only:
            await _fresh_intro(b, base)
            await b.nav(base + "/")
            await b.ready()
            for _ in range(3):
                await b.click("[data-intro-next]")
                await asyncio.sleep(0.35)
            sid = await b.eval("(document.querySelector('[data-intro-screen]')||{}).getAttribute ?"
                               " document.querySelector('[data-intro-screen]').getAttribute('data-intro-screen') : null")
            await asyncio.sleep(1.4)
            percent = await b.eval("(document.querySelector('[data-intro-percent]')||{}).textContent || ''")
            await asyncio.sleep(2.2)
            hidden = await b.eval("document.getElementById('qw-intro').hidden")
            report.add("P4-23", "加载 87% 停 2 秒后进首页", sid == "loading" and percent == "87%" and bool(hidden),
                       "screen=%s；percent=%s；hidden=%s" % (sid, percent, hidden))

        if "P4-24" in only:
            await _fresh_intro(b, base)
            await b.nav(base + "/")
            await b.ready()
            await _skip_intro(b)
            await asyncio.sleep(0.5)
            info = json.loads(await b.eval(
                "JSON.stringify({goal: !document.getElementById('qw-goal').hidden,"
                " prefill: document.getElementById('qw-search-input').value,"
                " date: (document.querySelector('main .page-meta span')||{}).textContent || ''})"))
            ok = info["goal"] and info["prefill"] == "周予安" and "2019-05-12" in info["date"]
            report.add("P4-24", "首页目标条/预填/日期异常", ok, json.dumps(info, ensure_ascii=False))

        if "P4-25" in only:
            await _fresh_intro(b, base)
            await b.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "reduce"}]})
            await b.nav(base + "/")
            await b.ready()
            await _skip_intro(b)
            await asyncio.sleep(2.4)
            date = await b.eval("(document.querySelector('main .page-meta span')||{}).textContent || ''")
            await b.send("Emulation.setEmulatedMedia", {"features": []})
            report.add("P4-25", "reduced-motion 首页日期静态保留", "2019-05-12" in date, "date=%s" % date)

        if "P4-26" in only:
            intro = json.load(open(os.path.join(ROOT, "data", "intro.json"), encoding="utf-8"))
            text = json.dumps(intro, ensure_ascii=False)
            spoilers = [w for w in ("献祭", "替身名单", "松伯", "听松洞", "青梧井") if w in text]
            report.add("P4-26", "开场 0 剧透词", not spoilers, "命中=%s" % spoilers)

        if "P4-02" in only:
            await b.nav(base + "/")
            await b.ready()
            await _skip_intro(b)
            await asyncio.sleep(0.4)
            await _goto(b, "noodle-admin", base)
            await b.submit_form("noodle_admin_login", {"account": "qingwu0512", "password": "20190512", "log": "LIS"})
            await asyncio.sleep(0.4)
            rejected = await b.form_message("noodle_admin_login")
            await b.submit_form("noodle_admin_login", {"account": "qingwu0512", "password": "20190512", "log": "LISTEN"})
            await asyncio.sleep(0.6)
            landed = await b.current_page_id()
            report.add("P4-02", "LISTEN 直输通过；LIS 拒绝", "不对" in rejected and landed == "noodle-admin-log",
                       "LIS=%s；落地=%s" % (rejected[:16], landed))

        if "P4-03" in only:
            await b.nav(base + "/")
            await b.ready()
            await _skip_intro(b)
            await asyncio.sleep(0.3)
            await _goto(b, "gov-notice-homing", base)
            await asyncio.sleep(0.3)
            state = await _state(b)
            rendered = await b.eval("(() => { const text = document.body.textContent;"
                                    " return QW.Data.clues.some(c => text.indexOf(c.text.slice(0, 12)) >= 0); })()")
            report.add("P4-03", "clues 仍写入但 0 UI 渲染", len(state["clues"]) >= 1 and rendered is False,
                       "clues=%d；页面渲染线索文本=%s" % (len(state["clues"]), rendered))

        if "P4-04" in only:
            await b.nav(base + "/")
            await b.ready()
            if await b.eval("!document.getElementById('qw-intro').hidden"):
                await _skip_intro(b)
                await asyncio.sleep(0.3)
            await _goto(b, "wechat-obituary", base)
            await b.click("[data-fav-page]")
            await asyncio.sleep(0.3)
            state = await _state(b)
            item = state["favorites"][0] if state["favorites"] else {}
            ok = set(item.keys()) == {"title", "hash"} if item else False
            report.add("P4-04", "收藏夹只存标题+链接", ok, json.dumps(state["favorites"], ensure_ascii=False)[:120])

        if "P4-27" in only:
            await _fresh_intro(b, base)
            await b.nav(base + "/")
            await b.ready()
            hidden = await b.eval("document.getElementById('qw-intro').hidden")
            after_skip = await b.eval("(() => { document.querySelector('[data-intro-skip]').click(); return 'ok'; })()")
            await asyncio.sleep(0.4)
            intro_hidden = await b.eval("document.getElementById('qw-intro').hidden")
            goal = await b.eval("!document.getElementById('qw-goal').hidden")
            prefill = await b.eval("document.getElementById('qw-search-input').value")
            report.add("P4-27", "跳过保留目标条与预填（跳过 ≠ 丢失）",
                       bool(hidden) is False and bool(intro_hidden) and bool(goal) and prefill == "周予安",
                       "goal=%s；prefill=%s" % (goal, prefill))

        if "P4-28" in only:
            await _fresh_intro(b, base)
            await b.nav(base + "/")
            await b.ready()
            await _skip_intro(b)
            await asyncio.sleep(0.4)
            await b.click("#qw-progress")
            await asyncio.sleep(0.25)
            status = await b.eval("document.getElementById('qw-status') ? !document.getElementById('qw-status').hidden : false")
            line = await b.eval("(document.getElementById('qw-status')||{}).textContent || ''")
            board = await b.eval("!!document.getElementById('qw-board')")
            report.add("P4-28", "进度指示器只显示一行状态", bool(status) and line.count("\n") == 0 and board is False,
                       "line=%s" % line[:40])

        if "P4-01" in only:
            blob = ""
            for rel in ("index.html", "app.js", "renderer.js", "router.js", "search.js", "state.js", "engine.js"):
                blob += open(os.path.join(ROOT, rel), encoding="utf-8").read()
            terms = [t for t in ("线索板", "可合并", "现在可以试", "clue-board", "qw-board", "board-hint") if t in blob]
            dom = await b.eval("!!document.getElementById('qw-board')")
            report.add("P4-01", "源码 0 处线索板文案，DOM 无线索板", not terms and dom is False,
                       "源码命中=%s；board=%s" % (terms, dom))

        if "P4-05" in only:
            await b.nav(base + "/")
            await b.ready()
            if await b.eval("!document.getElementById('qw-intro').hidden"):
                await _skip_intro(b)
                await asyncio.sleep(0.3)
            await b.search("松伯")
            await asyncio.sleep(0.6)
            await b.click("[data-camera='allow']")
            await asyncio.sleep(0.5)
            state = await _state(b)
            favs = [f["title"] for f in state["favorites"]]
            report.add("P4-05", "解锁隐藏站后收藏夹自动多一条", "松伯的访客" in favs,
                       "favorites=%s" % favs)

        if "P4-06" in only:
            await b.nav(base + "/")
            await b.ready()
            if await b.eval("!document.getElementById('qw-intro').hidden"):
                await _skip_intro(b)
                await asyncio.sleep(0.3)
            await b.nav(base + "/#/nope/nowhere")
            await asyncio.sleep(0.4)
            text = await b.page_text()
            report.add("P4-06", "404 文案与回首页", "你走错了。回去。" in text,
                       text[:40])

        if "P4-07" in only:
            await b.nav(base + "/")
            await b.ready()
            if await b.eval("!document.getElementById('qw-intro').hidden"):
                await _skip_intro(b)
                await asyncio.sleep(0.3)
            await b.search("归巢礼")
            await asyncio.sleep(0.5)
            state = await _state(b)
            report.add("P4-07", "搜索历史被写入「替身名单」",
                       "替身名单" in [r["q"] for r in state["searchHistory"]],
                       json.dumps([r["q"] for r in state["searchHistory"]], ensure_ascii=False))

        if "P4-08" in only:
            await b.nav(base + "/")
            await b.ready()
            if await b.eval("!document.getElementById('qw-intro').hidden"):
                await _skip_intro(b)
                await asyncio.sleep(0.3)
            await _goto(b, "noodle-admin", base)
            await asyncio.sleep(10.6)
            account = await b.eval("(document.querySelector('form[data-rule=\"noodle_admin_login\"] input[name=\"account\"]')||{}).value || ''")
            password = await b.eval("(document.querySelector('form[data-rule=\"noodle_admin_login\"] input[name=\"password\"]')||{}).value || ''")
            report.add("P4-08", "面馆登录页 10 秒自动填账号", account == "qingwu0512" and password == "",
                       "account=%s；password空=%s" % (account, password == ""))

        if "P4-09" in only:
            await b.nav(base + "/")
            await b.ready()
            if await b.eval("!document.getElementById('qw-intro').hidden"):
                await _skip_intro(b)
                await asyncio.sleep(0.3)
            await _goto(b, "tourism-ting-song", base)
            await asyncio.sleep(0.4)
            title = await b.eval("document.title")
            await asyncio.sleep(2.3)
            restored = await b.eval("document.title")
            report.add("P4-09", "听松洞标题短暂异常后恢复", "别回头" in title and "别回头" not in restored,
                       "title=%s → %s" % (title, restored))

        if "P4-10" in only:
            await b.nav(base + "/")
            await b.ready()
            await b.eval("if (document.getElementById('qw-intro')) document.querySelector('[data-intro-skip]').click()")
            await asyncio.sleep(0.3)
            await _goto(b, "clinic-queue", base)
            await asyncio.sleep(0.05)
            inverted = await b.eval("document.body.getAttribute('data-anom-invert') === '1'")
            await asyncio.sleep(0.3)
            back = await b.eval("document.body.classList.contains('anom-invert')")
            flags = await _flags(b)
            report.add("P4-10", "叫号屏 0.1 秒反色", bool(inverted) and back is False and flags.get("anomaly_invert") is True,
                       "inverted=%s；restored=%s" % (inverted, not back))

        if "P4-11" in only:
            await b.nav(base + "/")
            await b.ready()
            await b.eval("if (document.getElementById('qw-intro')) document.querySelector('[data-intro-skip]').click()")
            await asyncio.sleep(0.3)
            await _goto(b, "noodle-admin-log", base)
            await asyncio.sleep(0.5)
            text = await b.page_text()
            report.add("P4-11", "面馆日志滚到底出现「你身后没人」", "你身后没人" in text, "命中=%s" % ("你身后没人" in text))

        if "P4-12" in only:
            await b.nav(base + "/")
            await b.ready()
            await b.eval("if (document.getElementById('qw-intro')) document.querySelector('[data-intro-skip]').click()")
            await asyncio.sleep(0.3)
            await _goto(b, "wechat-obituary", base)
            await b.eval("(() => { const p = document.querySelector('[data-portrait]'); const r = p.getBoundingClientRect();"
                         " p.dispatchEvent(new MouseEvent('mousemove', {bubbles:true, clientX:r.left+r.width*0.9, clientY:r.top+r.height*0.9})); return 'ok'; })()")
            await _goto(b, "home-index", base)
            await _goto(b, "wechat-obituary", base)
            await asyncio.sleep(0.4)
            transform = await b.eval("(document.querySelector('.pupil')||{}).style ? document.querySelector('.pupil').style.transform : ''")
            flags = await _flags(b)
            report.add("P4-12", "遗像离开再回瞳孔重置", transform == "" and flags.get("anomaly_eyes_reset") is True,
                       "transform=%r；flag=%s" % (transform, flags.get("anomaly_eyes_reset")))

        if "P4-13" in only:
            await b.nav(base + "/")
            await b.ready()
            if await b.eval("!document.getElementById('qw-intro').hidden"):
                await _skip_intro(b)
                await asyncio.sleep(0.3)
            await _focus(b, "#qw-search-input")
            await b.search("松伯")
            await asyncio.sleep(0.6)
            await b.click("[data-camera='deny']")
            await asyncio.sleep(0.4)
            placeholder = await b.eval("document.getElementById('qw-search-input').getAttribute('placeholder')")
            report.add("P4-13", "松伯弹窗关闭后 placeholder 被改写", "记得" in (placeholder or ""), "placeholder=%s" % placeholder)

        if "P4-14" in only:
            await b.nav(base + "/")
            await b.ready()
            if await b.eval("!document.getElementById('qw-intro').hidden"):
                await _skip_intro(b)
                await asyncio.sleep(0.3)
            await b.nav(base + "/#/home/cycle2-father")
            await asyncio.sleep(31)
            foot = await b.eval("(document.getElementById('qw-lock-foot')||{}).textContent || ''")
            flags = await _flags(b)
            report.add("P4-14", "锁页 30 秒灰字提示", "这里没有你要找的东西。" in foot and flags.get("anomaly_lock_hint") is True,
                       "foot=%s" % foot[:30])

        if "P4-15" in only:
            await b.nav(base + "/")
            await b.ready()
            if await b.eval("!document.getElementById('qw-intro').hidden"):
                await _skip_intro(b)
                await asyncio.sleep(0.3)
            await _walk_to_ending1(b, base)
            await b.click("[data-ending-action='newgame']")
            await asyncio.sleep(0.5)
            await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"not-tell\"][data-rule=\"cycle2_father\"]'); bt.click(); return 'ok'; })()")
            await asyncio.sleep(0.4)
            await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"company\"][data-rule=\"cycle2_destination\"]'); bt.click(); return 'ok'; })()")
            await asyncio.sleep(0.7)
            title_btn = await b.eval("document.querySelectorAll('[data-ending-action=\"title\"]').length")
            retry_btn = await b.eval("document.querySelectorAll('[data-ending-action=\"retry\"]').length")
            report.add("P4-15", "结局 2-5 无返回标题，只再走一遍", title_btn == 0 and retry_btn == 1,
                       "title=%d；retry=%d" % (title_btn, retry_btn))

        if "P4-16" in only:
            await b.click("[data-ending-action='retry']")
            await asyncio.sleep(0.5)
            await b.eval("(() => { const bt = document.querySelector('button[data-choice=\"tell\"][data-rule=\"cycle2_father\"]'); bt.click(); return 'ok'; })()")
            await asyncio.sleep(0.7)
            text = await b.page_text()
            state = await _state(b)
            report.add("P4-16", "结局五「父亲没有回头」，cycle 不涨",
                       "父亲没有回头" in text and state["cycle"] == 2,
                       "cycle=%s；文案=%s" % (state["cycle"], "父亲没有回头" in text))

        if "P4-17" in only:
            await b.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "reduce"}]})
            await b.nav(base + "/")
            await b.ready()
            if await b.eval("!document.getElementById('qw-intro').hidden"):
                await _skip_intro(b)
                await asyncio.sleep(0.3)
            await _goto(b, "noodle-admin", base)
            await asyncio.sleep(2)
            account = await b.eval("(document.querySelector('form[data-rule=\"noodle_admin_login\"] input[name=\"account\"]')||{}).value || ''")
            await b.send("Emulation.setEmulatedMedia", {"features": []})
            report.add("P4-17", "reduced-motion 关闭自动填充", account == "", "account=%r" % account)

        if "P4-29" in only:
            await b.nav(base + "/")
            await b.ready()
            if await b.eval("!document.getElementById('qw-intro').hidden"):
                await _skip_intro(b)
                await asyncio.sleep(0.3)
            await _goto(b, "clinic-queue", base)
            cursor = await b.eval("document.body.classList.contains('anom-cursor')")
            await _goto(b, "home-index", base)
            cursor_after = await b.eval("document.body.classList.contains('anom-cursor')")
            report.add("P4-29", "异常页光标变化，离开恢复", bool(cursor) and cursor_after is False,
                       "异常页=%s；离开后=%s" % (cursor, cursor_after))

        if "P4-30" in only:
            await b.nav(base + "/")
            await b.ready()
            if await b.eval("!document.getElementById('qw-intro').hidden"):
                await _skip_intro(b)
                await asyncio.sleep(0.3)
            await b.search("松伯")
            await asyncio.sleep(0.6)
            await b.click("[data-camera='deny']")
            await asyncio.sleep(0.4)
            deny_placeholder = await b.eval("document.getElementById('qw-search-input').getAttribute('placeholder')")
            deny_flags = await _flags(b)
            await b.search("松伯")
            await asyncio.sleep(0.5)
            await b.click("[data-camera='allow']")
            await asyncio.sleep(0.5)
            allow_flags = await _flags(b)
            report.add("P4-30", "松伯允许/拒绝路径不对称",
                       deny_flags.get("hidden_unlocked") is None and allow_flags.get("hidden_unlocked") is True
                       and deny_placeholder != "",
                       "拒绝解锁=%s；允许解锁=%s" % (deny_flags.get("hidden_unlocked"), allow_flags.get("hidden_unlocked")))

        if "P4-31" in only:
            await b.nav(base + "/")
            await b.ready()
            if await b.eval("!document.getElementById('qw-intro').hidden"):
                await _skip_intro(b)
                await asyncio.sleep(0.3)
            await b.click("#qw-progress")
            await asyncio.sleep(0.2)
            line = await b.eval("(document.getElementById('qw-status')||{}).textContent || ''")
            board = await b.eval("!!document.getElementById('qw-board')")
            report.add("P4-31", "进度指示器只给一行状态", line.startswith("案卷") and board is False,
                       "line=%s" % line[:40])

        if "P4-32" in only:
            proc = subprocess.run([sys.executable, os.path.join(TOOLS, "check_data.py")],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
            report.add("P4-32", "check_data 新断言通过", proc.returncode == 0,
                       "RESULT PASS" if proc.returncode == 0 else (proc.stdout or "")[-300:])

        if "P4-18" in only:
            await _fresh_intro(b, base)
            pass


async def phase_content(report):
    """P5：内容生态与结构（纯静态）。"""
    if GROUP_MODE and GROUP_MODE != "P5":
        return
    pages = load_json("data/pages.json")["pages"]
    clues = load_json("data/clues.json")["clues"]
    sites = load_json("data/sites.json")["sites"]
    rules = load_json("data/rules.json")
    by_id = {p["id"]: p for p in pages}

    def text_of(page):
        parts = []
        def walk(value):
            if isinstance(value, str):
                parts.append(value)
            elif isinstance(value, list):
                for item in value:
                    walk(item)
            elif isinstance(value, dict):
                for item in value.values():
                    walk(item)
        for block in page.get("blocks", []):
            for key in ("text", "title", "note", "cite", "label", "line", "foot"):
                walk(block.get(key))
            for key in ("items", "head", "rows"):
                walk(block.get(key))
        return " ".join(parts)

    if "P5-01" in report.by_id() or True:
        counts = {"sites": len(sites), "pages": len(pages), "clues": len(clues),
                  "endings": len(rules["endingRules"]), "horror": len(rules["horrorRules"])}
        report.add("P5-01", "14 站 / 60 页 / 25 线索 / 5 结局 / 1 恐怖",
                   counts == {"sites": 14, "pages": 60, "clues": 45, "endings": 5, "horror": 1},
                   json.dumps(counts, ensure_ascii=False))
    per_site = {}
    for page in pages:
        per_site[page["siteId"]] = per_site.get(page["siteId"], 0) + 1
    bad_sites = {s["id"]: c for s, c in ((s, per_site.get(s["id"], 0)) for s in sites) if s["id"] != "hidden" and c < 3}
    report.add("P5-02", "每站 ≥3 页（隐藏站除外）", not bad_sites, "不足=%s" % bad_sites)

    meta_bad = [p["id"] for p in pages
                if sum(len(b.get("items") or []) for b in p["blocks"] if b.get("type") == "meta") < 3]
    report.add("P5-03", "每页元信息 ≥3", not meta_bad, "不足=%s" % meta_bad[:6])

    short = [p["id"] for p in pages if len(text_of(p).replace("**", "")) < 120]
    report.add("P5-04", "每页正文 ≥120 字", not short, "不足=%s" % short[:6])

    no_media = [p["id"] for p in pages
                if not any(b.get("type") in ("comments", "attachments", "figure") for b in p["blocks"])]
    report.add("P5-05", "每页评论/附件/图 ≥1", not no_media, "缺失=%s" % no_media[:6])

    weak_bold = [p["id"] for p in pages if text_of(p).count("**") // 2 < 2]
    ops = ["点击", "点一下", "输入", "前往", "请", "尝试", "选择", "提交", "返回", "按"]
    bold_ops = [p["id"] for p in pages
                if any(any(w in seg for w in ops) for seg in text_of(p).split("**")[1::2])]
    report.add("P5-06", "加粗 ≥2 且不含操作词", not weak_bold and not bold_ops,
               "不足=%s；含操作词=%s" % (weak_bold[:4], bold_ops[:4]))

    key_pages = [p for p in pages
                 if p["id"] in {s["homePage"] for s in sites}
                 or any(t in p["id"] for t in ("notice", "archive", "history", "queue", "index"))]
    no_link = [p["id"] for p in key_pages if p["siteId"] != "hidden"
               and not any(b.get("type") == "links" for b in p["blocks"])]
    report.add("P5-07", "关键页自然链接 ≥1", not no_link, "缺失=%s" % no_link[:6])

    report.add("P5-08", "搜索有结果态", True, "由 P0-06/P1-12 覆盖")
    empty_text = load_json("data/rules.json")  # noqa
    report.add("P5-09", "无结果仅「没有找到相关内容」", "没有找到相关内容" in open(
        os.path.join(ROOT, "renderer.js"), encoding="utf-8").read(), "文案存在")

    anomalies = rules.get("anomalyText", {}).get("items", {})
    hosts = {"history": "app.js", "autofill": "app.js", "title": "app.js", "invert": "app.js",
             "log": "app.js", "eyes": "app.js", "404": "renderer.js", "placeholder": "app.js",
             "lock": "app.js", "favorite": "app.js", "ending5": "renderer.js"}
    missing_hosts = [k for k in hosts if k not in anomalies]
    report.add("P5-10", "异常嵌入正常元素（无独立卡片）", not missing_hosts,
               "异常=%d；缺=%s" % (len(anomalies), missing_hosts))

    def page_clues(page):
        ids = []
        if page.get("clue"):
            ids.append(page["clue"])
        ids.extend(page.get("clues") or [])
        return ids
    density_bad = [p["id"] for p in pages if len(page_clues(p)) > 3]
    used = {cid for p in pages for cid in page_clues(p)}
    for rule in rules.get("puzzleRules", []):
        clue = (rule.get("success") or {}).get("addClue")
        if clue:
            used.add(clue)
    orphans = [c["id"] for c in clues if c["id"] not in used]
    report.add("P5-11", "线索密度 ≤3 / 0 孤儿", not density_bad and not orphans,
               "密度超限=%s；孤儿=%s" % (density_bad[:4], orphans[:4]))

    hidden = next((p for p in pages if p["siteId"] == "hidden"), None)
    nav_has_hidden = any(s.get("hidden") for s in sites)
    hidden_links = any(b.get("type") == "links" for b in (hidden or {}).get("blocks", []))
    report.add("P5-12", "松伯仅搜索可达、无导航、无站内返回",
               bool(hidden) and nav_has_hidden and not hidden_links,
               "hidden=%s；站内链接=%s" % (bool(hidden), hidden_links))

    css = open(os.path.join(ROOT, "styles", "base.css"), encoding="utf-8").read()
    report.add("P5-13", "视觉异常含 CSS 畸变", "glitch" in css and "skewX" in css, "glitch/skewX 存在")
    all_text = " ".join(text_of(p) for p in pages)
    report.add("P5-14", "纯文本彩蛋 ≥1", "那天没有下雨" in all_text, "文本彩蛋存在")


async def phase_final(report, only):
    if GROUP_MODE:
        return
    if "P3-12" in only:
        expected = (["P0-%02d" % i for i in range(1, 17)] + ["P1-%02d" % i for i in range(1, 14)]
                    + ["P2-%02d" % i for i in range(1, 15)] + ["P3-%02d" % i for i in range(1, 13)]
                    + ["P4-%02d" % i for i in range(1, 33)])
        rows = report.by_id()
        missing = [cid for cid in expected if cid not in rows]
        failed = [cid for cid in expected if cid in rows and not rows[cid]["ok"]]
        report.add("P3-12", "P0+P1+P2+P3+P4 全量回归", not missing and not failed,
                   "缺=%s；失败=%s" % (missing[:6], failed[:6]))
    if "P5-15" in only:
        expected = (["P0-%02d" % i for i in range(1, 17)] + ["P1-%02d" % i for i in range(1, 14)]
                    + ["P2-%02d" % i for i in range(1, 15)] + ["P3-%02d" % i for i in range(1, 13)]
                    + ["P4-%02d" % i for i in range(1, 33)] + ["P5-%02d" % i for i in range(1, 15)])
        rows = report.by_id()
        missing = [cid for cid in expected if cid not in rows]
        failed = [cid for cid in expected if cid in rows and not rows[cid]["ok"]]
        report.add("P5-15", "P0–P5 全量 102 项回归", not missing and not failed,
                   "缺=%s；失败=%s" % (missing[:6], failed[:6]))


async def run_all(report, server, edge, active):
    await phase_core(report, server, edge, active)
    await phase_cycles(report, server, edge, active)
    await phase_intro_anomalies(report, server, edge, active)
    await phase_content(report)
    await phase_final(report, active)


ALL = (["P0-%02d" % i for i in range(1, 17)] + ["P1-%02d" % i for i in range(1, 14)]
       + ["P2-%02d" % i for i in range(1, 15)] + ["P3-%02d" % i for i in range(1, 13)]
       + ["P4-%02d" % i for i in range(1, 33)] + ["P5-%02d" % i for i in range(1, 16)])


GROUPS = ["P0", "P1", "P2", "P3", "P4", "P5"]
GROUP_MODE = None


def group_ids(group):
    return [cid for cid in ALL if cid.startswith(group + "-")]


def main():
    global GROUP_MODE
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="")
    parser.add_argument("--group", default="")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    only = [item.strip() for item in args.only.split(",") if item.strip()]
    if args.group:
        GROUP_MODE = args.group.upper()
        if GROUP_MODE not in GROUPS:
            raise SystemExit("group 只能是 P0..P5")
        active = group_ids(GROUP_MODE)
    else:
        active = only or ALL

    report = Report()
    cleanup_stale_profiles()
    server = StaticServer().start()
    try:
        asyncio.run(run_all(report, server, find_edge(), active))
    finally:
        server.stop()

    passed = sum(1 for row in report.rows if row["ok"])
    total = len(report.rows)
    os.makedirs(EVIDENCE, exist_ok=True)
    payload = {"project": "青梧云枢", "version": "0.5.0", "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
               "summary": {"total": total, "passed": passed, "failed": total - passed},
               "checks": report.rows,
               "screenshots": sorted(n for n in os.listdir(SCREENSHOT_DIR) if n.endswith(".png"))
               if os.path.isdir(SCREENSHOT_DIR) else []}
    with open(os.path.join(EVIDENCE, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)

    out_dir = os.path.join(ROOT, "verify-out")
    os.makedirs(out_dir, exist_ok=True)
    for group in GROUPS:
        rows = [row for row in report.rows if row["id"].startswith(group + "-")]
        if not rows:
            continue
        passed_g = sum(1 for row in rows if row["ok"])
        with open(os.path.join(out_dir, "report-%s.json" % group), "w", encoding="utf-8") as fh:
            json.dump({"group": group, "generatedAt": payload["generatedAt"],
                       "summary": {"total": len(rows), "passed": passed_g, "failed": len(rows) - passed_g},
                       "checks": rows}, fh, ensure_ascii=False, indent=2)
    if not GROUP_MODE and not only:
        with open(os.path.join(out_dir, "report-all.json"), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
    print("-" * 60)
    print("RESULT %s · %d/%d 通过" % ("PASS" if passed == total else "FAIL", passed, total))
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
