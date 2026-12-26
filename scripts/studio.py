"""Local rule studio. External previews live in a private temporary directory."""
import argparse
import threading
import json
import sys
import tempfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from subprocess import SubprocessError
import webbrowser

sys.dont_write_bytecode = True

import hwlib
import review_markdown
import rulebook


class StudioServer(ThreadingHTTPServer):
    preview_dir = None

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


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(hwlib.SKILL_DIR / "studio"), **kwargs)

    def reply(self, data, status=200):
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
        super().end_headers()

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send_error(403)
        if self.path == "/config":
            try:
                with self.server.lock:
                    config = rulebook.library(self.server.library)
                    rules, modules = rulebook.builtin_ids()
                    self.reply(dict(**config, builtinRules=sorted(rules), builtinModules=sorted(modules)))
            except (ValueError, OSError, TypeError, KeyError) as exc:
                self.reply({"error": str(exc)}, 400)
            return
        super().do_GET()

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host or
                self.headers.get("Origin") != "http://" + self.server.host or
                self.headers.get_content_type() != "application/json"):
            return self.send_error(403)
        if self.path not in ("/save", "/render", "/open"):
            return self.send_error(404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 500000:
                raise ValueError("请求超过 500 KB 或为空")
            data = json.loads(self.rfile.read(size))
            raw, changes = data["rule"], data.get("modules", {})
            if not isinstance(raw, dict) or not isinstance(changes, dict):
                raise ValueError("规则和模块必须是对象")
            with self.server.lock:
                root = self.server.library
                if self.path == "/save":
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
            if self.path == "/open":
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


def create_server(port, library=None):
    server = StudioServer(("127.0.0.1", port), Handler)
    server.library = library
    server.lock = threading.Lock()
    server.host = f"127.0.0.1:{server.server_port}"
    return server


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=18642)
    p.add_argument("--library", type=Path)
    p.add_argument("--open", action="store_true")
    args = p.parse_args()
    server = create_server(args.port, args.library)
    url = "http://" + server.host + "/"
    print(url, flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
