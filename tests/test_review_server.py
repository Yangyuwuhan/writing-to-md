"""Exercise the live proofreader against a real project, without starting a GUI."""
from contextlib import ExitStack
import http.client
import json
import re
import sys
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urljoin, urlsplit

from smoke_support import SKILL, fixture, run, write_fragment

sys.path.insert(0, str(SKILL / "scripts"))
import review_server


class ReviewSession(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root, scans = stack.enter_context(fixture())
        self.work = root.resolve() / "校对"
        run("flow.py", "start", "--work", self.work, "--input", scans, "--library", root / "rules")
        write_fragment(self.work, 1, "仅作上下文")
        write_fragment(self.work, 2, {"solution": [
            {"text": "得 3", "doubt": "数字模糊", "doubt_box": [50, 70, 350, 160]},
            {"text": "验算", "doubt": "检查原字"},
        ], "continuation": True})
        server = review_server.create_server(self.work, [2])
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.url = urlsplit(server.url)

    def request(self, resource="", body=None, status=200, origin=None):
        conn = http.client.HTTPConnection(self.url.netloc, timeout=10)
        try:
            conn.request("GET" if body is None else "POST", urljoin(self.url.path, resource),
                         None if body is None else json.dumps(body),
                         {"Origin": origin or "http://" + self.url.netloc, "Content-Type": "application/json"})
            reply = conn.getresponse()
            data = reply.read()
            self.assertEqual(reply.status, status, data[:300])
            return json.loads(data) if reply.headers.get_content_type() == "application/json" else data
        finally:
            conn.close()

    def test_nested_questions_and_stale_revision(self):
        def version():
            return re.search(rb'data-version="([^"]+)"', self.request())[1].decode()

        html = self.request().decode()
        self.assertIn("blocks[0].solution[0]", html)
        self.assertIn('class="zoom"', html)
        self.assertIn('class="mark"', html)
        self.assertIn("../../pages/page-001.png", html)
        first = dict(page=2, version=version())
        self.assertEqual(self.request("action", dict(first, action="confirm"))["checked"], [2])
        change = dict(first, action="correct", question=0, value="得 5")
        self.assertEqual(self.request("action", change)["open_questions"], 1)
        self.request("action", change, 400)
        self.request("action", dict(first, action="confirm"), 400)
        kept = self.request("action", dict(page=2, version=version(), action="keep", question=0))
        self.assertEqual((kept["revision"], kept["open_questions"]), (3, 0))
        status = json.loads(run("flow.py", "status", "--work", self.work).stdout)
        self.assertNotIn(2, status["visual_review"]["checked"])
        final = dict(page=2, version=version(), action="confirm")
        self.assertEqual(self.request("action", final)["checked"], [2])
        current = json.loads((self.work / "work/transcripts/page-002.doc.json").read_bytes())
        self.assertEqual(current["blocks"][0]["solution"], [{"text": "得 5"}, {"text": "验算"}])
        before = self.work / "work/history/page-002/v0001.json"
        self.assertFalse((self.work / "work/incoming/page-002.json").exists())
        self.assertEqual(json.loads(before.read_bytes())["blocks"][0]["solution"][0]["text"], "得 3")
        # Updating only the context image also invalidates the current page.
        pages = self.work / "work/pages"
        (pages / "page-001.png").write_bytes((pages / "page-002.png").read_bytes())
        self.request("action", final, 400)
        status = json.loads(run("flow.py", "status", "--work", self.work).stdout)
        self.assertNotIn(2, status["visual_review"]["checked"])

    @patch("reader.open_markdown")
    def test_only_open_selected_pages(self, launch):
        self.request()
        self.assertFalse((self.work / "work/.cache/draft/review-pages.md").exists())
        self.assertTrue(self.request("../../pages/page-001.png").startswith(b"\x89PNG"))
        self.request("../../project.json", status=404)
        self.request("action", {"action": "open"}, 403, origin="null")
        launch.assert_not_called()
        self.assertTrue(self.request("action", {"action": "open", "path": "other.md"})["opened"])
        path = self.work / "work/.cache/draft/review-pages.md"
        launch.assert_called_once_with(path)
        text = path.read_text(encoding="utf8")
        self.assertIn("得 3", text)
        self.assertNotIn("仅作上下文", text)


if __name__ == "__main__":
    unittest.main()
