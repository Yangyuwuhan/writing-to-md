"""Loopback Studio API and preview parity, with a disposable project."""
from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from smoke_support import SKILL, run


def check(project):
    with subprocess.Popen([sys.executable, "-B", str(SKILL / "scripts/studio.py"),
                           "--port", "0", "--work", str(project)], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, encoding="utf8", errors="replace") as server:
        try:
            origin = server.stdout.readline().strip().rstrip("/")
            if not origin:
                raise AssertionError(server.stderr.read())
            def api(path, data=None, expected=200, site=origin):
                client = HTTPConnection(origin.split("//")[1], timeout=5)
                try:
                    client.request("POST" if data is not None else "GET", path,
                                   json.dumps(data) if data is not None else None,
                                   {"Origin": site, "Content-Type": "application/json"})
                    response = client.getresponse()
                    body = response.read()
                    assert response.status == expected, (response.status, body[:200])
                    if expected == 200:
                        return json.loads(body)
                finally:
                    client.close()
            config = api("/config")
            profile = config["presets"]["学术"]
            data = dict(profile=profile, source=config["catalog"]["question"]["example"])
            assert api("/profile", {"profile": profile})["profile"] == profile
            preview = api("/render", data)
            assert preview["markdown"].strip() == run("rules.py", "preview", "--module", "question").stdout.strip()
            api("/apply", data, 403, site="http://example.invalid")
            bad = dict(profile, overrides={"note": {"example": "<!-- wtm:note -->"}})
            api("/apply", dict(data, profile=bad), 400)
            assert not (project / "style.json").exists()
            assert api("/apply", data) == preview
            assert json.loads((project / "style.json").read_bytes()) == api("/config")["profile"] == profile
        finally:
            server.terminate()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        (work / "project.json").write_text("{}")
        check(work)
    print("ok: local Studio and CLI parity")
