#!/usr/bin/env python3
"""Local static server for the community face-safety prototype.

The prototype deliberately keeps biometric templates in the browser's
localStorage.  This server only serves files and exposes a health endpoint so
that the demo can be run without installing a web framework.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parent


class DemoRequestHandler(SimpleHTTPRequestHandler):
    """Serve the static demo and a small health endpoint."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(self)")
        super().end_headers()

    def do_GET(self):  # noqa: N802 - required by BaseHTTPRequestHandler
        clean_path = self.path.split("?", 1)[0]
        if clean_path in {"/", "/index.html"}:
            # The explicit mapping also works on Windows paths containing
            # non-ASCII characters, where the stdlib directory index can be
            # overly conservative about locating the default document.
            self.path = "/static/index.html"
            super().do_GET()
            return
        if clean_path == "/api/health":
            payload = {
                "ok": True,
                "service": "社区善意安防原型",
                "storage": "browser-local",
                "version": "1.0.0",
            }
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def log_message(self, fmt, *args):
        # Keep the terminal useful during a classroom demo.
        print(f"[{self.log_date_time_string()}] {fmt % args}")


def main() -> None:
    parser = argparse.ArgumentParser(description="社区安防人脸识别本地原型")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，默认仅本机访问")
    parser.add_argument("--port", type=int, default=8765, help="监听端口，默认 8765")
    args = parser.parse_args()

    os.chdir(ROOT)
    server = ThreadingHTTPServer((args.host, args.port), DemoRequestHandler)
    print(f"社区善意安防原型已启动: http://{args.host}:{args.port}")
    print("数据只保存在当前浏览器 localStorage。按 Ctrl+C 停止服务。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭服务…")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
