#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""青梧云枢 · 本地静态服务（Python 标准库，无第三方依赖）。

用法：
  python serve.py                # 8123 起，自动找空闲端口，并打开浏览器
  python serve.py --port 9000    # 指定起始端口
  python serve.py --no-open      # 不自动打开浏览器

之所以需要它：浏览器在 file:// 下禁止 fetch 本地 JSON。
直接双击 index.html 也能跑，但走的是 data/bundle.js 降级路径。
"""

import argparse
import getpass
import http.server
import json
import os
import socket
import socketserver
import sys
import threading
import webbrowser

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.abspath(__file__))


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".json": "application/json; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".svg": "image/svg+xml",
        ".webmanifest": "application/manifest+json",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            try:
                with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as fh:
                    html = fh.read()
                user = ""
                try:
                    user = getpass.getuser()
                except Exception:
                    user = ""
                if user:
                    inject = "<script>window.__QW_USER__=%s;</script>\n" % json.dumps(user, ensure_ascii=False)
                    html = html.replace("</head>", inject + "</head>", 1)
                body = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            except Exception:
                pass
        super().do_GET()

    def log_message(self, fmt, *args):
        sys.stdout.write("  %s\n" % (fmt % args))


def port_in_use(port):
    """Windows 的 SO_REUSEADDR 会允许重复绑定，所以先探连接再试绑定。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.25)
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            return True
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            return True
    return False


def find_port(start):
    for port in range(start, start + 40):
        if not port_in_use(port):
            return port
    raise SystemExit("从 %d 起找不到空闲端口，请用 --port 指定。" % start)


def main():
    parser = argparse.ArgumentParser(description="青梧云枢本地静态服务")
    parser.add_argument("--port", type=int, default=8123, help="起始端口（默认 8123）")
    parser.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    args = parser.parse_args()

    port = find_port(args.port)
    url = "http://127.0.0.1:%d/" % port

    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("127.0.0.1", port), Handler) as httpd:
        print("青梧云枢 · 本地服务已启动")
        print("  地址：%s" % url)
        print("  目录：%s" % ROOT)
        print("  虚构演示平台，不连接任何真实业务系统。Ctrl+C 停止。")
        if not args.no_open:
            threading.Timer(0.6, lambda: webbrowser.open(url)).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n已停止。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
