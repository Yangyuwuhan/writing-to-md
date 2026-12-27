"""Local rule editor, optionally with an overview and review of one project."""
import argparse
import threading
import json
import sys
import tempfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from subprocess import SubprocessError
import webbrowser

sys.dont_write_bytecode = True

import hwlib
import project
import review_markdown
import review_server
import rulebook
import workspace

STATIC = hwlib.SKILL_DIR / "studio"


class StudioServer(ThreadingHTTPServer):
    preview_dir = None
    work = None

    def navigation(self, active):
        return workspace.navigation(self.base, self.work is not None, active)

    def open_preview(self, markdown):
        from reader import open_markdown

        with self.lock:
            if self.preview_dir is None:
                self.preview_dir = tempfile.TemporaryDirectory(prefix="wtm-studio-", ignore_cleanup_errors=True)
            path = Path(self.preview_dir.name) / "preview.md"
            path.write_text(markdown, encoding="utf-8", newline="\n")
            open_markdown(path)

    def server_close(self):
        super().server_close()
        if self.preview_dir is not None:
            self.preview_dir.cleanup()


class Handler(review_server.Handler):
    def reply(self, data, status=200):
        self.send(data, status=status)

    def do_GET(self):
        server = self.server
        if self.headers.get("Host") != server.host:
            return self.send_error(403)
        try:
            if server.work and self.path.startswith(server.base + "work/"):
                return super().do_GET()
            if server.work and self.path == server.base:
                with server.lock:
                    html = workspace.overview(server.work, server.navigation("overview"))
                return self.send(html.encode(), "text/html; charset=utf-8")
            if server.work and self.path == server.base + "cover":
                return self.send(workspace.cover(server.work), "image/png")
            if self.path in (server.base + "w.svg", "/favicon.ico"):
                return self.send((STATIC / "w.svg").read_bytes(), "image/svg+xml")
            if self.path == server.rules:
                html = (STATIC / "index.html").read_text(encoding="utf8")
                return self.send(html.replace("<!--navigation-->", server.navigation("rules")).encode(),
                                 "text/html; charset=utf-8")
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

    def do_POST(self):
        server = self.server
        if server.work and self.path == server.checks + "action":
            return super().do_POST()
        if (self.headers.get("Host") != self.server.host or
                self.headers.get("Origin") != "http://" + self.server.host or
                self.headers.get_content_type() != "application/json"):
            return self.send_error(403)
        opening = server.work and self.path == server.base + "launch"
        if not opening and self.path not in (server.rules + key for key in ("save", "render", "open")):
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
            with self.server.lock:
                root = self.server.library
                if self.path == server.rules + "save":
                    profile = rulebook.save_rule(raw, changes, root)
                    return self.reply(dict(profile=profile))
                modules = rulebook.library(root)["modules"]
                if changes.keys() & set(rulebook.builtin_ids()[1]):
                    raise ValueError("内置模块为只读")
                profile = rulebook.resolve(raw, {**modules, **changes})
            from document import preview
            source = data.get("source")
            if source is None:
                samples = [block for item in profile["modules"] for block in item["examples"]]
                source = json.dumps(samples, ensure_ascii=False, indent=2)
            if not isinstance(source, str):
                raise ValueError("页面 JSON 必须为字符串")
            if self.path == server.rules + "open":
                markdown, _ = preview(source, profile)
                self.server.open_preview(markdown)
                return self.reply({"opened": True})
            result = dict(profile=profile, artifacts=rulebook.artifacts(profile), source=source)
            try:
                result["markdown"], result["warnings"] = preview(source, profile)
                result["html"] = review_markdown.render(result["markdown"])
            except (ValueError, TypeError, KeyError, IndexError) as exc:
                result["previewError"] = str(exc)
            self.reply(result)
        except (ValueError, TypeError, KeyError, OSError, RuntimeError, SubprocessError, AttributeError, IndexError) as exc:
            self.reply({"error": str(exc)}, 400)


def create_server(port, library=None, work=None):
    if work:
        project.page_index(work)
        project.snapshot(work)
    server = StudioServer(("127.0.0.1", port), Handler)
    server.library = library
    if work:
        review_server.configure(server, work, [], workspace=True)
        server.rules = server.base + "rules/"
    else:
        server.lock = threading.Lock()
        server.host = f"127.0.0.1:{server.server_port}"
        server.rules = server.base = "/"
    return server


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int)
    location = p.add_mutually_exclusive_group()
    location.add_argument("--work", type=Path, help="show a transcription project, including live review")
    location.add_argument("project_dir", nargs="?", type=Path, help="project folder dropped on Studio.cmd")
    p.add_argument("--library", type=Path)
    p.add_argument("--open", action="store_true")
    args = p.parse_args()
    work = args.work or args.project_dir
    port = args.port if args.port is not None else (0 if work else 18642)
    try:
        server = create_server(port, args.library, work.expanduser().resolve() if work else None)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        p.error(str(exc))
    origin = "http://" + server.host
    url = origin + server.base
    if work:
        print(json.dumps(dict(workspace_url=url, review_url=server.url,
                              rules_url=origin + server.rules)), flush=True)
    else:
        print(url, flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
