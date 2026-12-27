"""Exercise the loopback server against an isolated library."""
import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import studio


class StudioTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.server = studio.create_server(0, self.root)
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)

    def request(self, path, body=None, status=200, **headers):
        conn = http.client.HTTPConnection(self.server.host, timeout=5)
        try:
            values = {"Origin": "http://" + self.server.host, "Content-Type": "application/json"}
            values.update(headers)
            conn.request("GET" if body is None else "POST", path,
                         None if body is None else json.dumps(body), values)
            response = conn.getresponse()
            data = response.read()
            self.assertEqual(response.status, status, data)
            self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
            if response.headers.get_content_type() == "application/json":
                return json.loads(data)
        finally:
            conn.close()

    def test_boundary(self):
        self.request("/config", status=403, Host="invalid")
        self.request("/save", {}, 403, Origin="null")
        self.request("/save", {}, 403, **{"Content-Type": "text/plain"})
        self.request("/open", {}, 403, Origin="null")
        self.request("/save", {"rule": {}}, 400)
        self.request("/save", {"rule": self.request("/config")["rules"]["daily"]}, 400)
        self.assertFalse(list(self.root.iterdir()))

    def test_render_save(self):
        config = self.request("/config")
        self.assertEqual(set(config["builtinRules"]), {"study", "daily"})
        rule = dict(config["rules"]["study"], id="demo", name="测试")
        payload = {"rule": rule, "source": '["私密稿 $x+1$"]'}
        result = self.request("/render", payload)
        self.assertIn("私密稿", result["markdown"])
        self.assertNotIn("html", result)
        self.assertNotIn("artifacts", result)
        self.assertIn("previewError", self.request("/render", dict(payload, source="{}")))
        self.assertFalse(list(self.root.iterdir()))
        self.request("/save", payload)
        expected = studio.rulebook.artifacts(result["profile"])
        self.assertEqual(expected["RULE.md"], result["instructions"])
        for name, text in expected.items():
            saved = (self.root / "rules" / "demo" / name).read_text(encoding="utf8")
            self.assertEqual(saved, text)
            self.assertNotIn("私密稿", saved)
        self.assertEqual(self.request("/config")["rules"]["demo"], rule)

    @patch("reader.open_markdown")
    def test_open_uses_only_the_rendered_page(self, launch):
        rule = self.request("/config")["rules"]["study"]
        payload = {"rule":rule, "source":'[{"heading":"手写笔记"}]',
                   "path":str(self.root / "other.md"), "markdown":"错误内容"}
        rendered = self.request("/render", payload)
        self.assertIsNone(self.server.preview_dir)
        self.request("/open", dict(payload, source="{}"), 400)
        launch.assert_not_called()
        self.assertTrue(self.request("/open", payload)["opened"])
        path = launch.call_args.args[0]
        self.assertEqual(path.name, "preview.md")
        self.assertEqual(path.parent, Path(self.server.preview_dir.name))
        self.assertEqual(path.read_text(encoding="utf8"), rendered["markdown"])
        self.assertFalse(list(self.root.iterdir()))
        launch.side_effect = RuntimeError("未配置阅读器")
        error = self.request("/open", dict(payload, source='["第二稿"]'), 400)
        self.assertIn("未配置阅读器", error["error"])
        self.assertEqual(path.read_text(encoding="utf8"), "第二稿")
        self.server.shutdown()
        self.server.server_close()
        self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
