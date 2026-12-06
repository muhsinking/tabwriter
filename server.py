#!/usr/bin/env python3
"""Tab Writer local server.

Serves the editor (index.html) and reads and writes the tab files in ./tabs.
It listens on this computer only (127.0.0.1) and touches nothing outside ./tabs.

    python3 server.py            start, and open the app in the browser
    python3 server.py --no-open  start without opening a browser
"""

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TABS = ROOT / "tabs"
TRASH = TABS / ".trash"
HOST = "127.0.0.1"
PORT = 4173
URL = f"http://localhost:{PORT}/"
MAX_BYTES = 2_000_000

# Requests must be addressed to this server by its local name and, when the
# browser says where the page came from, that page must be this app. Together
# with the X-Tab-Writer header on every change, this keeps other websites open
# in the same browser from reading or writing tab files.
ALLOWED_HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
ALLOWED_ORIGINS = {f"http://{host}" for host in ALLOWED_HOSTS}
BAD_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


class Refused(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def tab_path(name):
    """The file for a tab name, or Refused if the name could leave ./tabs."""
    if (
        not name
        or len(name) > 120
        or name != name.strip()
        or name.startswith(".")
        or BAD_NAME.search(name)
    ):
        raise Refused(400, "That name can't be used for a tab file.")
    path = TABS / (name + ".txt")
    if path.resolve().parent != TABS.resolve():
        raise Refused(400, "That name can't be used for a tab file.")
    return path


class Handler(BaseHTTPRequestHandler):
    server_version = "TabWriter"

    def log_message(self, fmt, *args):
        pass  # keep the terminal quiet; errors still go back to the page

    def do_GET(self):
        self.route("GET")

    def do_PUT(self):
        self.route("PUT")

    def do_POST(self):
        self.route("POST")

    def do_DELETE(self):
        self.route("DELETE")

    def route(self, method):
        url = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qs(url.query)
        try:
            if self.headers.get("Host") not in ALLOWED_HOSTS:
                raise Refused(403, "This server only answers on localhost.")
            if method == "GET" and url.path in ("/", "/index.html"):
                body = (ROOT / "index.html").read_bytes()
                return self.reply(200, body, "text/html; charset=utf-8")
            if not url.path.startswith("/api/"):
                raise Refused(404, "Not found.")
            origin = self.headers.get("Origin")
            if origin is not None and origin not in ALLOWED_ORIGINS:
                raise Refused(403, "Requests from other sites are refused.")
            if method != "GET" and self.headers.get("X-Tab-Writer") != "1":
                raise Refused(403, "Requests from other sites are refused.")
            self.reply_json(200, self.api(method, url.path, query))
        except Refused as refusal:
            self.reply_json(refusal.status, {"error": refusal.message})
        except Exception as err:  # report it to the page instead of dropping the connection
            self.reply_json(500, {"error": f"{type(err).__name__}: {err}"})

    def api(self, method, path, query):
        def arg(key):
            values = query.get(key)
            if not values:
                raise Refused(400, f"Missing {key}.")
            return values[0]

        if path == "/api/tabs" and method == "GET":
            TABS.mkdir(exist_ok=True)
            found = [p for p in TABS.glob("*.txt") if p.is_file() and not p.name.startswith(".")]
            found.sort(key=lambda p: p.stem.lower())
            return {"tabs": [{"name": p.stem, "modified": p.stat().st_mtime} for p in found]}

        if path == "/api/tab" and method == "GET":
            file = tab_path(arg("name"))
            if not file.is_file():
                raise Refused(404, "That tab file is not there any more.")
            return {"name": file.stem, "text": file.read_text(encoding="utf-8")}

        if path == "/api/tab" and method == "PUT":
            file = tab_path(arg("name"))
            data = self.body()
            if query.get("create") and file.exists():
                raise Refused(409, "A tab with that name already exists.")
            TABS.mkdir(exist_ok=True)
            # Write beside the file, then swap it in, so a crash can't leave half a tab.
            partial = file.with_name("." + file.name + ".saving")
            partial.write_bytes(data)
            os.replace(partial, file)
            return {"name": file.stem}

        if path == "/api/rename" and method == "POST":
            source = tab_path(arg("from"))
            target = tab_path(arg("to"))
            if not source.is_file():
                raise Refused(404, "That tab file is not there any more.")
            if target.exists() and not target.samefile(source):
                raise Refused(409, "A tab with that name already exists.")
            os.rename(source, target)
            return {"name": target.stem}

        if path == "/api/tab" and method == "DELETE":
            file = tab_path(arg("name"))
            if not file.is_file():
                raise Refused(404, "That tab file is not there any more.")
            # Deleted tabs are moved aside, not destroyed.
            TRASH.mkdir(parents=True, exist_ok=True)
            os.replace(file, TRASH / f"{file.stem} {time.strftime('%Y-%m-%d %H%M%S')}.txt")
            return {"deleted": file.stem}

        raise Refused(404, "Not found.")

    def body(self):
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise Refused(411, "Missing content length.")
        if length < 0 or length > MAX_BYTES:
            raise Refused(413, "That tab is too large to save.")
        data = self.rfile.read(length)
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            raise Refused(400, "Tab files must be plain UTF-8 text.")
        return data

    def reply_json(self, status, payload):
        self.reply(status, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")

    def reply(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)


def already_running():
    try:
        with urllib.request.urlopen(f"http://{HOST}:{PORT}/api/tabs", timeout=1) as res:
            return res.headers.get("Server", "").startswith(Handler.server_version)
    except Exception:
        return False


def main():
    open_browser = "--no-open" not in sys.argv[1:]
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError:
        if already_running():
            print(f"Tab Writer is already running at {URL}")
            if open_browser:
                webbrowser.open(URL)
            return 0
        print(f"Port {PORT} is in use by something else, so Tab Writer can't start.", file=sys.stderr)
        return 1
    TABS.mkdir(exist_ok=True)
    print(f"Tab Writer is running at {URL}")
    print(f"Tab files are in {TABS}")
    print("Press Ctrl+C to stop.")
    if open_browser:
        webbrowser.open(URL)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
