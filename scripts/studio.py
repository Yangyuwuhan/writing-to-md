"""Local style playground. Only the optional bound project's style.json is writable."""
import argparse
import hashlib
import json
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile
import webbrowser

sys.dont_write_bytecode = True

import hwlib
import styles
import rulebook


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
            target = self.server.target
            return self.reply(dict(presets={name: rulebook.preset(name) for name in rulebook.SCENES},
                                   catalog=rulebook.CATALOG, project=target.parent.name if target else "",
                                   workspace=hashlib.sha256(str(target).encode()).hexdigest() if target else "",
                                   profile=self.server.profile))
        super().do_GET()

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host or
                self.headers.get("Origin") != "http://" + self.server.host or
                self.headers.get_content_type() != "application/json"):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 500000:
                raise ValueError("请求过大或为空")
            data = json.loads(self.rfile.read(size))
            validate = styles.checked_profile if self.path in ("/profile", "/apply") else styles.profile
            profile = validate(data["profile"])
            if self.path == "/profile":
                return self.reply(dict(profile=profile))
            if not isinstance(data["source"], str):
                raise ValueError("源稿必须为文字")
            if data.get("format") == "json":
                from document import preview
                markdown, hints = preview(data["source"], profile)
            else:
                markdown, hints = styles.render(data["source"].replace("\r\n", "\n"), profile)
            target = self.server.target
            if self.path == "/apply" and target:
                with NamedTemporaryFile("w", dir=target.parent, encoding="utf8", delete=False) as f:
                    json.dump(profile, f, ensure_ascii=False, indent=2)
                Path(f.name).replace(target)
                self.server.profile = profile
            elif self.path != "/render":
                return self.send_error(404)
            self.reply(dict(markdown=markdown, warnings=hints, profile=profile))
        except (ValueError, TypeError, KeyError, OSError, RecursionError) as exc:
            self.reply({"error": str(exc)}, 400)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=18642)
    p.add_argument("--work", type=Path)
    p.add_argument("--open", action="store_true")
    args = p.parse_args()
    target = None
    if args.work:
        hwlib.require_project(args.work.resolve())
        target = args.work.resolve() / "style.json"
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.target = target
    server.profile = styles.profile(json.loads(target.read_text(encoding="utf-8-sig"))) if target and target.exists() else None
    server.host = f"127.0.0.1:{server.server_port}"
    url = "http://" + server.host + "/"
    print(url, flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
