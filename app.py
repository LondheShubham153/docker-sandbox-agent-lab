"""Loopback-only web interface for the sandboxed task-board agent."""

import argparse
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Lock

from agentic import ALTERNATE_GOAL, GOAL, MODEL, run_browser

APP_DIR = Path(__file__).resolve().parent
ASSETS = {
    "/": ("app.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/tws-logo.png": ("tws-logo.png", "image/png"),
}


def make_handler(model, origin):
    active = Lock()

    class TaskBoardHandler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            if self.path == "/healthz":
                content, media = b"ok", "text/plain"
            elif self.path in ASSETS:
                filename, media = ASSETS[self.path]
                content = (APP_DIR / filename).read_bytes()
                if self.path == "/":
                    content = content.replace(b"{{GOAL}}", escape(GOAL).encode()).replace(
                        b"{{ALTERNATE_GOAL}}", escape(ALTERNATE_GOAL).encode()
                    )
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", media)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)

        def do_POST(self):
            if self.path != "/run":
                self.send_error(404)
                return
            if self.headers.get("Origin") != origin or self.headers.get("Host") != origin.split("://", 1)[1]:
                self.send_error(403, "Open the app at its published local URL")
                return
            if self.headers.get_content_type() != "application/json":
                self.send_error(415)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 8192:
                    raise ValueError
                body = json.loads(self.rfile.read(size))
                goal = body["goal"].strip()
                if not 0 < len(goal) <= 1000:
                    raise ValueError
            except (ValueError, TypeError, AttributeError, KeyError):
                self.send_error(400, "Enter a goal of up to 1000 characters")
                return
            if not active.acquire(blocking=False):
                self.send_error(409, "An agent run is already in progress")
                return

            def emit(event):
                self.wfile.write((json.dumps(event) + "\n").encode())
                self.wfile.flush()

            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                emit({"type": "start", "model": model})
                try:
                    run_browser(goal, model, emit)
                except RuntimeError as exc:
                    emit({"type": "error", "message": str(exc)})
                except (BrokenPipeError, ConnectionResetError):
                    pass
                except Exception:
                    emit({"type": "error", "message": "The local browser run failed."})
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                active.release()

    return TaskBoardHandler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--origin")
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args()
    origin = args.origin or f"http://127.0.0.1:{args.port}"
    with ThreadingHTTPServer((args.bind, args.port), make_handler(args.model, origin)) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
