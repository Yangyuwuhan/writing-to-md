"""Exercise the loopback server against an isolated library."""
import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest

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
        self.assertIn("previewError", self.request("/render", dict(payload, source="{}")))
        self.assertFalse(list(self.root.iterdir()))
        self.request("/save", payload)
        for name in ("RULE.md", "GUIDE.md", "schema.json"):
            saved = (self.root / "rules" / "demo" / name).read_text(encoding="utf8")
            self.assertEqual(saved, result["artifacts"][name])
            self.assertNotIn("私密稿", saved)
        self.assertEqual(self.request("/config")["rules"]["demo"], rule)


if __name__ == "__main__":
    unittest.main()
