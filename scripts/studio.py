"""One loopback workspace with separate links for each opened project."""
import argparse
import errno
from http.client import HTTPConnection, HTTPException
from http.server import ThreadingHTTPServer
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
from subprocess import SubprocessError
import sys
import tempfile
import threading
import time
import webbrowser
from zipfile import ZipFile, ZIP_DEFLATED

sys.dont_write_bytecode = True

import hwlib
import page_schema
import project
import review_server
import rulebook
import workspace
from bundle import figure_name

STATIC = hwlib.SKILL_DIR / "studio"
PORT = 18642


def example_files(markdown, figures):
    """Use identical relative paths for a reader preview and its downloaded ZIP."""
    yield "preview.md", markdown.encode("utf-8")
    for name, asset in figures.items():
        yield "figures/" + name, asset.read_bytes()


class Session:
    """A tab must keep using its original project and library when the home page changes."""

    def __init__(self, owner, library, work, pages):
        self.server_port = owner.server_port
        self.host = owner.host
        self.library = library
        self.work = work
        if work:
            review_server.configure(self, work, pages or [], workspace=pages is None)
        else:
            self.base = "/" if not owner.sessions else "/" + secrets.token_urlsafe(20) + "/"
        self.lock = owner.lock
        self.rules = self.base + "rules/" if work else self.base

    def navigation(self, active):
        return workspace.navigation(self.base, self.work is not None, active)


class StudioServer(ThreadingHTTPServer):
    preview_dir = None
    # Windows SO_REUSEADDR may allow a second process to bind a live port.
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, port):
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.lock = threading.Lock()
        self.active = None
        self.sessions = {}

    def activate(self, library, work, pages=None):
        if work:
            project.page_index(work)
            project.snapshot(work)
        key = (library, work, tuple(pages) if pages is not None else None)
        with self.lock:
            if key not in self.sessions:
                self.sessions[key] = Session(self, library, work, pages)
            session = self.sessions[key]
            if pages is None:
                self.active = session
            origin = "http://" + self.host
            return dict(workspace_url=origin + "/", review_url=session.url if work else None,
                        rules_url=origin + session.rules if pages is None else None)

    def lookup(self, path):
        with self.lock:
            if path == "/":
                return self.active
            prefix = "/" + path[1:].partition("/")[0] + "/"
            fallback = None
            for session in self.sessions.values():
                if session.base == prefix:
                    return session
                if session.base == "/":
                    fallback = session
            return fallback

    def open_preview(self, markdown, figures):
        from reader import open_markdown

        with self.lock:
            if self.preview_dir is None:
                self.preview_dir = tempfile.TemporaryDirectory(prefix="wtm-studio-", ignore_cleanup_errors=True)
            folder = Path(tempfile.mkdtemp(dir=self.preview_dir.name))
            for name, contents in example_files(markdown, figures):
                target = folder / name
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(contents)
            open_markdown(folder / "preview.md")

    def server_close(self):
        super().server_close()
        if self.preview_dir is not None:
            self.preview_dir.cleanup()


class Handler(review_server.Handler):
    def reply(self, data, status=200):
        self.send(data, status=status)

    @property
    def session(self):
        return self.server.lookup(self.path)

    def page(self, html, base):
        # At the fixed home address, resolve links and actions against this session.
        html = html.replace("<head>", f'<head><base href="{base}">', 1)
        self.send(html.encode(), "text/html; charset=utf-8")

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send_error(403)
        if self.path == "/favicon.ico":
            return self.send((STATIC / "w.svg").read_bytes(), "image/svg+xml")
        server = self.session
        if not server:
            return self.send_error(404)
        try:
            if server.work and self.path.startswith(server.base + "work/"):
                return super().do_GET()
            if server.work and not server.workspace:
                return self.send_error(404)
            if server.work and self.path in ("/", server.base):
                with server.lock:
                    html = workspace.overview(server.work, server.navigation("overview"))
                return self.page(html, server.base)
            if server.work and self.path == server.base + "cover":
                return self.send(workspace.cover(server.work), "image/png")
            if self.path == server.base + "w.svg":
                return self.send((STATIC / "w.svg").read_bytes(), "image/svg+xml")
            if self.path in (server.base + "theme.js", server.rules + "theme.js"):
                return self.send((STATIC / "theme.js").read_bytes(), "text/javascript; charset=utf-8")
            if self.path == server.rules or (not server.work and self.path == "/"):
                html = (STATIC / "index.html").read_text(encoding="utf8")
                return self.page(html.replace("<!--navigation-->", server.navigation("rules")), server.rules)
            if self.path == server.rules + "config":
                with server.lock:
                    config = rulebook.library(server.library)
                    rules, modules = rulebook.builtin_ids()
                    initial = project.settings(server.work)["rule"] if server.work else None
                    return self.reply(dict(**config, builtinRules=sorted(rules), builtinModules=sorted(modules),
                                           initialRule=initial))
            # Only explicitly named assets are public within the session.
            for name, mime in (("app.js", "text/javascript"), ("style.css", "text/css"),
                               ("graph.svg", "image/svg+xml")):
                if self.path == server.rules + name:
                    return self.send((STATIC / name).read_bytes(), mime + "; charset=utf-8")
            if server.work and self.path == server.base + "workspace.js":
                return self.send((STATIC / "workspace.js").read_bytes(), "text/javascript; charset=utf-8")
            self.send_error(404)
        except (ValueError, OSError, TypeError, KeyError) as exc:
            self.reply({"error": str(exc)}, 400)

    def activate(self):
        # Only a local launcher with a one-use file in the same user's home can
        # select a project. Never accept a project or library path from the web.
        token = self.headers.get("X-WTM-Launch", "")
        if (self.headers.get("Host") != self.server.host or "Origin" in self.headers
                or not re.fullmatch("[0-9a-f]{40}", token)):
            return self.send_error(403)
        try:
            path = ticket(token)
            if path.is_symlink() or not 0 <= time.time() - path.stat().st_mtime < 30:
                return self.send_error(403)
            request = project.read(path)
            if request["port"] != self.server.server_port:
                return self.send_error(403)
            path.unlink()
            work = Path(request["work"]) if request["work"] else None
            try:
                urls = self.server.activate(Path(request["library"]), work, request["pages"])
            except (ValueError, KeyError, TypeError, OSError) as exc:
                return self.reply(dict(receipt=request["receipt"], error=str(exc)))
            self.reply(dict(receipt=request["receipt"], urls=urls))
        except (ValueError, KeyError, TypeError, OSError):
            self.send_error(400)

    def do_POST(self):
        if self.path == "/_activate":
            return self.activate()
        if (self.headers.get("Host") != self.server.host or
                self.headers.get("Origin") != "http://" + self.server.host or
                self.headers.get_content_type() != "application/json"):
            return self.send_error(403)
        server = self.session
        if not server:
            return self.send_error(404)
        if server.work and self.path == server.checks + "action":
            return super().do_POST()
        if server.work and not server.workspace:
            return self.send_error(404)
        opening = server.work and self.path == server.base + "launch"
        if not opening and self.path not in (server.rules + key for key in ("save", "delete", "render", "open", "download")):
            return self.send_error(404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 500000:
                raise ValueError("请求超过 500 KB 或为空")
            data = json.loads(self.rfile.read(size))
            if opening:
                with server.lock:
                    workspace.launch(server.work, data["target"])
                return self.reply({"opened": True})
            raw, changes = data["rule"], data.get("modules", {})
            if not isinstance(raw, dict) or not isinstance(changes, dict):
                raise ValueError("规则和模块必须是对象")
            with server.lock:
                root = server.library
                if self.path == server.rules + "delete":
                    backup = rulebook.delete_rule(raw["id"], root, expected=raw)
                    return self.reply(dict(backup=str(backup)))
                if self.path == server.rules + "save":
                    profile = rulebook.save_rule(raw, changes, root)
                    return self.reply(dict(profile=profile))
                library = rulebook.library(root)
                modules = library["modules"]
                if changes.keys() & set(rulebook.builtin_ids()[1]):
                    raise ValueError("内置模块为只读")
                profile = rulebook.resolve(raw, {**modules, **changes})
            from document import preview
            source = data.get("source")
            figures = {}
            if source is None:
                module = data.get("sampleModule")
                samples = [block for item in profile["modules"] if module is None or item["id"] == module
                           for block in item["examples"]]
                if not samples:
                    raise ValueError("请选择当前规则中的模块")
                # Only the bundled paper-folding example has a matching illustration.
                # Do not infer it from a user-supplied image box or Markdown path.
                if raw == library["rules"]["study"] and module in (None, "image"):
                    figures[figure_name(1, 1)] = hwlib.ASSETS / "folding.png"
                source = json.dumps(samples, ensure_ascii=False, indent=2)
            if not isinstance(source, str):
                raise ValueError("页面 JSON 必须为字符串")
            if self.path == server.rules + "download":
                if not figures:
                    raise ValueError("只有带插图的内置示例需要打包")
                markdown, _ = preview(source, profile, supplied=figures)
                contents = BytesIO()
                with ZipFile(contents, "w", compression=ZIP_DEFLATED) as archive:
                    for name, value in example_files(markdown, figures):
                        archive.writestr(name, value)
                return self.send(contents.getvalue(), "application/zip")
            if self.path == server.rules + "open":
                markdown, _ = preview(source, profile, supplied=figures)
                self.server.open_preview(markdown, figures)
                return self.reply({"opened": True})
            rulebook.check_examples(profile, profile["modules"])
            result = dict(profile=profile, instructions=page_schema.instructions(profile), source=source)
            try:
                result["markdown"], result["warnings"] = preview(source, profile, supplied=figures)
                result["illustrated"] = bool(figures)
            except (ValueError, TypeError, KeyError, IndexError) as exc:
                result["previewError"] = str(exc)
            self.reply(result)
        except (ValueError, TypeError, KeyError, OSError, RuntimeError, SubprocessError, AttributeError, IndexError) as exc:
            self.reply({"error": str(exc)}, 400)


def create_server(port, library=None, work=None, pages=None):
    server = StudioServer(port)
    try:
        if pages is not None:
            # Opening just a selection does not publish a full project dashboard.
            server.activate(library, None)
        server.urls = server.activate(library, work, pages)
        return server
    except Exception:
        server.server_close()
        raise


def ticket(token):
    return Path.home() / (".writing-to-md-launch-" + token)


def reuse(port, library, work, pages):
    """Pass a one-off activation to the running studio without sending paths to a busy port."""
    token = secrets.token_hex(20)
    receipt = secrets.token_hex(20)
    path = ticket(token)
    conn = HTTPConnection("127.0.0.1", port, timeout=15)
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    result = None
    try:
        with os.fdopen(descriptor, "w", encoding="utf8") as stream:
            json.dump(dict(receipt=receipt, port=port, library=str(library),
                           work=str(work) if work else None, pages=pages), stream)
        conn.request("POST", "/_activate", headers={"X-WTM-Launch": token})
        response = conn.getresponse()
        if response.status == 200:
            data = json.loads(response.read(8192))
            if isinstance(data, dict) and data.get("receipt") == receipt:
                result = data
    except (OSError, HTTPException, ValueError, KeyError):
        pass
    finally:
        conn.close()
        path.unlink(missing_ok=True)
    if result is not None:
        if "error" in result:
            raise ValueError(result["error"])
        return result["urls"]
    raise ValueError(f"端口 {port} 被其他程序占用或工作台无法复用。请关闭占用程序，或用 studio.py --port 0 启动独立工作台。")


def run(*, work=None, library=None, port=PORT, pages=None, review=False, launch=False):
    library = rulebook.user_root(library)
    work = work.expanduser().resolve() if work else None
    try:
        server = create_server(port, library, work, pages)
        urls = server.urls
    except OSError as exc:
        if not port or exc.errno != errno.EADDRINUSE:
            raise
        server = None
        urls = reuse(port, library, work, pages)
    url = urls["review_url" if review else "workspace_url"]
    print(json.dumps(urls) if work and not review else url, flush=True)
    try:
        if launch:
            webbrowser.open(url)
        if server:
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if server:
            server.server_close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=PORT)
    location = p.add_mutually_exclusive_group()
    location.add_argument("--work", type=Path, help="show a transcription project, including live review")
    location.add_argument("project_dir", nargs="?", type=Path, help="project folder dropped on Studio.cmd")
    p.add_argument("--library", type=Path)
    p.add_argument("--open", action="store_true")
    args = p.parse_args()
    try:
        run(work=args.work or args.project_dir, library=args.library, port=args.port, launch=args.open)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        p.error(str(exc))
