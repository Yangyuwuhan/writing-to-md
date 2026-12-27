"""Serve a single review session on the local computer."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import threading
import webbrowser

import document
import hwlib
import project
import reader
from revisions import Journal, encoded
import visual_review as review


def update(work, pages, data):
    """Apply one decision to the exact reviewed version through the existing journal."""
    import flow
    page = data.get("page")
    if type(page) is not int or page not in pages:
        raise ValueError("页码不在本次复核范围")
    journal = Journal(work, page)
    original = journal.path.read_bytes()
    stamp = review.signature(work, journal, project.page_index(work))
    if data.get("version") != review.version(stamp):
        raise ValueError("内容已经变化，请刷新页面后重新核对")
    if data["action"] == "confirm":
        return review.confirm(work, [page])
    style = project.snapshot(work)
    doc = document.validate_saved(document.parse(original.decode("utf-8-sig")), page, journal.path.name)
    questions = document.Page(doc["blocks"], style, page).questions
    number = data.get("question")
    if type(number) is not int or not 0 <= number < len(questions):
        raise ValueError("疑点不存在，请刷新页面")
    block, key = review.question_block(doc, questions[number])
    if data["action"] == "correct":
        value = data.get("value")
        if not isinstance(block[key], str) or not isinstance(value, str) or not value.strip():
            raise ValueError("请填写核对后的原文。图或组合块需用页稿修订")
        block[key] = value
    elif data["action"] != "keep" or not block[key]:
        raise ValueError("请先补全原文再解决疑点")
    del block["doubt"]
    if key != "doubt_box":
        block.pop("doubt_box", None)
    result = flow.submit(work, page, style, encoded(doc["blocks"]), force=True,
                         expected=original, confidence=doc["confidence"])
    return dict(page=page, revision=result["revision"], open_questions=result["open_questions"])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # Don't print private session URLs or filenames in the console.
        pass

    def send(self, payload, mime="application/json; charset=utf-8", status=200):
        if isinstance(payload, dict):
            payload = encoded(payload)
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        try:
            self.end_headers()
            self.wfile.write(payload)
        except ConnectionError:
            # A browser may cancel outstanding page images when navigating away.
            self.close_connection = True

    def end_headers(self):
        # Include the same protections on errors produced by BaseHTTPRequestHandler.
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'")
        super().end_headers()

    def do_GET(self):
        server = self.server
        if self.headers.get("Host") != server.host:
            return self.send_error(403)
        try:
            if self.path == server.checks + "visual-review.html":
                with server.lock:
                    toolbar = ""
                    if server.workspace:
                        # Follow the completed pages only for the full project workspace.
                        # Standalone review sessions stay confined to the selected pages.
                        server.pages = project.inspect(server.work)[0]["completed"]
                        toolbar = server.navigation("review")
                    html, reports = review.preview(server.work, server.pages, project.snapshot(server.work),
                                                   live=True, toolbar=toolbar)
                    files = set()
                    index = project.page_index(server.work)
                    for item in reports:
                        row = index["pages"][item["page"]-1]
                        files.update(project.page_context(server.work, row)["images"])
                        files.update(item["boundary_images"])
                        files.update([item["crop"], *item["additional_crops"]])
                    server.images = {server.base + Path(f).relative_to(server.work).as_posix(): Path(f)
                                     for f in files if f}
                return self.send(html.encode(), "text/html; charset=utf-8")
            if self.path == server.checks + "review.js":
                return self.send((hwlib.ASSETS / "review.js").read_bytes(), "text/javascript; charset=utf-8")
            path = server.images.get(self.path)
            if path and path.resolve() == path and path.suffix == ".png":
                return self.send(path.read_bytes(), "image/png")
            self.send_error(404)
        except (OSError, ValueError) as exc:
            self.send({"error": str(exc)}, status=400)

    def do_POST(self):
        server = self.server
        if (self.path != server.checks + "action" or self.headers.get("Host") != server.host
                or self.headers.get("Origin") != "http://" + server.host
                or self.headers.get_content_type() != "application/json"):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 500000:
                raise ValueError("请求大小无效")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or "action" not in data:
                raise ValueError("请提供复核操作")
            with server.lock:
                if data["action"] == "open":
                    # Use only the selected pages. No client-supplied path or command.
                    path = review.export_markdown(server.work, server.pages, project.snapshot(server.work))
                    reader.open_markdown(path)
                    result = {"opened": True, "file": str(path)}
                else:
                    result = update(server.work, server.pages, data)
            self.send(result)
        except (ValueError, OSError, RuntimeError) as exc:
            self.send({"error": str(exc)}, status=400)


def configure(server, work, pages, *, workspace=False):
    server.workspace = workspace
    server.work, server.pages = work.resolve(), list(pages)
    server.host = f"127.0.0.1:{server.server_port}"
    server.base = "/" + secrets.token_urlsafe(20) + "/"
    server.checks = server.base + hwlib.DIRS["checks"] + "/"
    server.url = "http://" + server.host + server.checks + "visual-review.html"
    server.images = {}
    server.lock = threading.Lock()
    return server


def create_server(work, pages):
    return configure(ThreadingHTTPServer(("127.0.0.1", 0), Handler), work, pages)


def serve(work, pages, launch):
    with create_server(work, pages) as server:
        print(server.url, flush=True)
        if launch:
            webbrowser.open(server.url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return {"closed": True, "pages": pages}
