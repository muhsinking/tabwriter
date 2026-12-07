#!/usr/bin/env python3
"""Tab Writer local server.

Serves the editor (index.html) and the recorded guitar notes it plays
(./sounds), and reads and writes the tab files in ./tabs.
It listens on this computer only (127.0.0.1) and writes nothing outside ./tabs.

This folder is also the copy of the GitHub repository that the page on the web
is published from, songs included. So at each start the server first brings in
whatever was published from somewhere else (pull, below), and it keeps
tabs/index.json, the list of songs that the page on the web reads.

    python3 server.py            start, and open the app in the browser
    python3 server.py --no-open  start without opening a browser
    python3 server.py --no-pull  start without asking GitHub for changes
"""

import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TABS = ROOT / "tabs"
TRASH = TABS / ".trash"
INDEX = TABS / "index.json"
SOUNDS = ROOT / "sounds"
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


def sound_file(path):
    """The bytes of a recorded note, for a path such as /sounds/FluidR3_GM/x-mp3/E2.mp3, or Refused if it is not one in ./sounds."""
    file = (SOUNDS / urllib.parse.unquote(path[len("/sounds/"):])).resolve()
    if file.suffix != ".mp3" or SOUNDS.resolve() not in file.parents or not file.is_file():
        raise Refused(404, "Not found.")
    return file.read_bytes()


def tab_files():
    found = [p for p in TABS.glob("*.txt") if p.is_file() and not p.name.startswith(".")]
    found.sort(key=lambda p: p.stem.lower())
    return found


# A line of a tab with no note on it, and the lines a tab file starts with.
EMPTY_ROW = re.compile(r"[A-Ga-g][#b]?\s*\|[-|\s]*")
SETTING = re.compile(r"(tuning|capo|tempo|step length|after a section|spacing|scroll speed):", re.IGNORECASE)


def nothing_written(path):
    """True for a tab with no note and no text in it yet, such as a new Untitled."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return False
    return all(
        not line.strip() or EMPTY_ROW.fullmatch(line.strip()) or SETTING.match(line.strip())
        for line in lines
    )


index_lock = threading.Lock()


def write_index():
    """Keep tabs/index.json, the list of songs that the page on the web shows.

    That page has no server to ask what is in ./tabs, so the list is a file
    published along with the songs. A tab with nothing written in it yet is
    left off the list. The file is only rewritten when the list has changed.
    """
    with index_lock:
        names = [p.stem for p in tab_files() if not nothing_written(p)]
        text = json.dumps({"tabs": names}, ensure_ascii=False, indent=2) + "\n"
        try:
            if INDEX.read_text(encoding="utf-8") == text:
                return
        except (OSError, UnicodeDecodeError):
            pass
        partial = INDEX.with_name(".index.json.saving")
        partial.write_text(text, encoding="utf-8")
        os.replace(partial, INDEX)


def pull():
    """Bring this folder up to date with GitHub before the app opens.

    A change published from somewhere else, such as an edit made on github.com,
    is then here too. It is only ever a fast-forward: when the new changes run
    into ones made here that are not published yet, git leaves every file as it
    is, and that is said.
    """
    if "--no-pull" in sys.argv[1:] or not (ROOT / ".git").exists():
        return
    quiet = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}  # never stop to ask for a password

    def git(*args, timeout):
        return subprocess.run(
            ["git", "-C", str(ROOT), *args], capture_output=True, text=True, timeout=timeout, env=quiet
        )

    try:
        before = git("rev-parse", "HEAD", timeout=5).stdout.strip()
        if git("fetch", "--quiet", timeout=10).returncode:
            print("GitHub could not be reached, so this is the copy already on this computer.")
            return
        merged = git("merge", "--ff-only", "--quiet", "@{upstream}", timeout=30)
        if merged.returncode:
            why = [line.strip() for line in merged.stderr.splitlines() if line.strip()][:6]
            print("GitHub has changes that were not brought in:")
            print("\n".join("  " + line for line in why))
        elif git("rev-parse", "HEAD", timeout=5).stdout.strip() != before:
            print("Brought in the latest changes from GitHub.")
    except (OSError, subprocess.TimeoutExpired):
        print("GitHub did not answer in time, so this is the copy already on this computer.")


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
            if method == "GET" and url.path.startswith("/sounds/"):
                return self.reply(200, sound_file(url.path), "audio/mpeg")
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
            write_index()  # the page asks whenever it comes to the front, so files put here by hand are listed too
            return {"tabs": [{"name": p.stem, "modified": p.stat().st_mtime} for p in tab_files()]}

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
            write_index()
            return {"name": file.stem}

        if path == "/api/rename" and method == "POST":
            source = tab_path(arg("from"))
            target = tab_path(arg("to"))
            if not source.is_file():
                raise Refused(404, "That tab file is not there any more.")
            if target.exists() and not target.samefile(source):
                raise Refused(409, "A tab with that name already exists.")
            os.rename(source, target)
            write_index()
            return {"name": target.stem}

        if path == "/api/tab" and method == "DELETE":
            file = tab_path(arg("name"))
            if not file.is_file():
                raise Refused(404, "That tab file is not there any more.")
            # Deleted tabs are moved aside, not destroyed.
            TRASH.mkdir(parents=True, exist_ok=True)
            os.replace(file, TRASH / f"{file.stem} {time.strftime('%Y-%m-%d %H%M%S')}.txt")
            write_index()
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
    sys.stdout.reconfigure(line_buffering=True)  # so each line shows as it is said, in a log too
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
    pull()
    TABS.mkdir(exist_ok=True)
    write_index()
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
