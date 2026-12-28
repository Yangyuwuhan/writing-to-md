import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_rules
from document import Page
import rulebook as rb
from smoke_support import run


class RulesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = rb.library(self.root)

    def test_bundled(self):
        self.assertEqual(build_rules.build(check=True, root=self.root), 6)
        for key, expected in (("study", "text heading image table annotation definition theorem proposition proof question solution note supplement summary"),
                              ("daily", "date text supplement")):
            profile = rb.load_rule(key, self.root)
            self.assertEqual([m["id"] for m in profile["modules"]], expected.split())
            generated = rb.artifacts(profile)
            for name in ("RULE.md", "GUIDE.md"):
                pages = re.findall(r"```json\n(.*?)\n```", generated[name], re.S)
                self.assertTrue(pages)
                for page in pages:
                    self.assertTrue(Page(json.loads(page), profile).markdown)
            schema = json.loads(generated["schema.json"])
            self.assertEqual([b["required"][0] for b in schema["$defs"]["block"]["oneOf"][1:]], expected.split())
        self.assertEqual(Page([{"supplement": "备忘"}], profile).markdown, "备忘")

    def test_annotation_target_schema(self):
        study = rb.artifacts(rb.load_rule("study", self.root))
        daily = rb.artifacts(rb.load_rule("daily", self.root))
        self.assertIn("target", study["RULE.md"])
        self.assertNotIn("target", daily["RULE.md"])
        for guide in (study, daily):
            self.assertIn("**文字**", guide["RULE.md"])
        branches = json.loads(study["schema.json"])["$defs"]["block"]["oneOf"][1:]
        enabled = [b for b in branches if "target" in b["properties"]]
        self.assertEqual([b["required"] for b in enabled], [["annotation"]])
        branch = enabled[0]
        target = branch["properties"]["target"]
        self.assertEqual(target["type"], "string")
        self.assertEqual(target["pattern"], r"\S")
        self.assertEqual(target["not"]["pattern"], r"[\r\n]")
        self.assertEqual(branch["if"], {"required": ["target"]})
        self.assertEqual(branch["then"]["properties"]["annotation"]["type"], "string")

    def test_target_can_still_name_a_custom_module(self):
        item = dict(self.data["modules"]["date"], id="target", examples=[{"target": "目标"}])
        rule = dict(self.data["rules"]["study"], id="custom", modules=["text", "target", "annotation"])
        profile = rb.save_rule(rule, {"target": item}, self.root)
        self.assertIn("目标", Page([{"target": "目标"}], profile).markdown)

    def test_continuation_and_doubt_schema(self):
        for key in ("study", "daily"):
            docs = rb.artifacts(rb.load_rule(key, self.root))
            self.assertIn("上一页", docs["RULE.md"])
            schema = json.loads(docs["schema.json"])
            self.assertEqual(schema["prefixItems"], [{"$ref": "#/$defs/block"}])
            self.assertEqual(schema["items"], {"$ref": "#/$defs/following"})
            self.assertEqual(schema["$defs"]["following"]["not"]["required"], ["continuation"])
            for branch in schema["$defs"]["block"]["oneOf"][1:]:
                props = branch["properties"]
                self.assertEqual(props["doubt_box"], {"$ref": "#/$defs/doubtBox"})
                self.assertEqual(branch["dependentRequired"]["doubt_box"], ["doubt"])
                if branch["required"][0] in {"image", "table", "heading"}:
                    self.assertNotIn("continuation", props)
                else:
                    self.assertEqual(props["continuation"], {"const": True})

    def test_existing_modules_named_after_metadata(self):
        custom = {key: dict(self.data["modules"]["date"], id=key, examples=[{key: "正文"}])
                  for key in ("continuation", "doubt_box")}
        rule = dict(self.data["rules"]["study"], id="custom", modules=["text", *custom])
        profile = rb.save_rule(rule, custom, self.root)
        page = Page([{"text": "开头"}, {"continuation": "内容"}, {"doubt_box": "文字"}], profile)
        self.assertIn("内容", page.markdown)
        self.assertIn("文字", page.markdown)
        self.assertFalse(page.continuation)
        self.assertFalse(page.questions)
        box = [1,2,3,4]
        page = Page([{"doubt_box": "续写", "continuation": True},
                     {"continuation": "正文", "doubt": "末字", "doubt_box": box}], profile)
        self.assertTrue(page.continuation)
        self.assertEqual(page.questions[0]["box"], box)

    def test_validation(self):
        daily = self.data["rules"]["daily"]
        for change in (dict(version=2), dict(id="../custom"), dict(modules=["text", "text"]),
                       dict(agent_document="覆盖"), dict(id="mine", agent_document="  "),
                       dict(modules=["text", "missing"]), dict(modules=["date"]),
                       dict(overrides={"table": {}}), dict(overrides={"text": {"type": "content"}}),
                       dict(overrides={"date": {"layout": "template", "template": "{{bad}}{{body}}"}})):
            with self.subTest(change=change), self.assertRaises(ValueError):
                rb.resolve(dict(daily, **change), self.data["modules"])
        with self.assertRaises(ValueError):
            rb.save_rule(daily, {}, self.root)
        with self.assertRaises(ValueError):
            rb.save_rule(dict(daily, id="personal"), {"date": self.data["modules"]["date"]}, self.root)
        for key in ("daily", "study", "../custom", "missing"):
            with self.assertRaises(ValueError):
                rb.delete_rule(key, self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_shared_module(self):
        item = dict(self.data["modules"]["date"], id="topic", examples=[{"topic": "短文"}])
        rule = dict(self.data["rules"]["daily"], id="one", modules=["text", "topic"], overrides={})
        snapshot = rb.save_rule(rule, {"topic": item}, self.root)
        rb.save_rule(dict(rule, id="two"), {}, self.root)
        rule["agent_document"] = "保留所有小标题。"
        rb.save_rule(rule, {"topic": dict(item, cue="新的提示")}, self.root)
        build_rules.build(rule="one", root=self.root)
        self.assertEqual((self.root / "rules/one/RULE.md").read_text(encoding="utf8"), rule["agent_document"])
        self.assertEqual(build_rules.build(check=True, root=self.root), 12)
        self.assertIn("新的提示", (self.root / "rules/two/RULE.md").read_text(encoding="utf8"))
        self.assertNotIn("新的提示", rb.artifacts(rb.validate_profile(snapshot))["RULE.md"])
        with self.assertRaises(ValueError):
            rb.save_rule(rule, {"topic": dict(item, examples=[{"topic": [{"math": "x"}]}])}, self.root)
        self.assertEqual(rb.load_rule("one", self.root)["modules"][-1]["cue"], "新的提示")
        self.assertNotIn("one", rb.library(self.root / "other")["rules"])
        with self.assertRaises(ValueError):
            rb.delete_rule("one", self.root, expected=dict(rule, name="旧规则名"))
        backup = rb.delete_rule("one", self.root, expected=rule)
        self.assertNotIn("one", rb.library(self.root)["rules"])
        self.assertEqual(json.loads((backup / "rule.json").read_bytes()), rule)
        self.assertEqual(rb.load_rule("two", self.root)["modules"][-1]["cue"], "新的提示")
        self.assertNotIn("新的提示", rb.artifacts(rb.validate_profile(snapshot))["RULE.md"])

    def test_can_clone_basic_types(self):
        copies = {}
        for original in ("text", "table", "image", "heading"):
            new = "my_" + original
            item = self.data["modules"][original]
            examples = [{new:b} if isinstance(b,str) else
                        {(new if k == original else k):v for k,v in b.items()} for b in item["examples"]]
            copies[new] = dict(item, id=new, examples=examples)
        raw = dict(self.data["rules"]["study"], id="copy", modules=["text",*copies])
        profile = rb.save_rule(raw, copies, self.root)
        page = Page([{"my_table":"|A|B|\n|---|---|\n| |0|"}, {"my_heading":"小节","level":3},
                     {"my_image":[1,1,500,500]}, {"my_text":"正文"}],profile)
        self.assertIn("### 小节",page.markdown)
        self.assertIn("图 p1-1",page.markdown)
        self.assertEqual(page.counts["table"],1)
        schema = json.loads((self.root / "rules/copy/schema.json").read_bytes())
        branches = schema["$defs"]["block"]["oneOf"]
        for key in ("text", "my_text"):
            branch = next(b for b in branches if b.get("required") == [key])
            self.assertEqual(branch["if"], {"properties": {key: {"const": ""}}})
            self.assertEqual(branch["then"], {"required": ["doubt"]})
            self.assertEqual(Page([{key: "正文"}], profile).markdown, "正文")
            with self.assertRaises(ValueError):
                Page([{key: ""}], profile)
            self.assertEqual(Page([{key: "", "doubt": "模糊"}], profile).markdown, "")

    def test_cli(self):
        run("rules.py", "--library", self.root, "create", "mini", "--modules", "text", "heading")
        run("rules.py", "clone", "mini", "another", "--library", self.root)
        path = self.root / "rules/another/GUIDE.md"
        path.write_text("stale", encoding="utf8")
        with self.assertRaises(ValueError):
            build_rules.build(check=True, root=self.root)
        self.assertEqual(path.read_text(encoding="utf8"), "stale")
        run("build_rules.py", "--rule", "another", "--library", self.root)
        run("build_rules.py", "--check", "--library", self.root)
        run("rules.py", "delete", "another", "--library", self.root, expect=2)
        self.assertTrue(path.is_file())
        response = run("rules.py", "delete", "another", "--yes", "--library", self.root)
        backup = Path(json.loads(response.stdout)["backup"])
        self.assertEqual(backup.parent, self.root.resolve() / "trash")
        self.assertFalse(path.parent.exists())
        run("rules.py", "save", backup / "rule.json", "--library", self.root)
        self.assertTrue(path.is_file())


if __name__ == "__main__":
    unittest.main()
