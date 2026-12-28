"""Module library, portable profiles and generated rule files."""
import copy
from datetime import datetime
import json
import os
from pathlib import Path
import re
import tempfile
from uuid import uuid4

BASE = Path(__file__).resolve().parents[1]
LAYOUTS = ("plain", "bold", "heading", "quote", "alert", "template")
BASIC = {"text", "heading", "image", "table"}
RESERVED = {"math", "figure", "label", "ink", "level", "doubt", "old", "color",
            "con", "prn", "aux", "nul", *(f"{p}{i}" for p in ("com", "lpt") for i in range(1, 10))}
FIELDS = {"id", "name", "type", "cue", "label", "layout", "template", "examples"}


def user_root(root=None):
    return Path(root or os.getenv("WTM_RULE_HOME") or Path.home() / ".writing-to-md").expanduser().resolve()


def builtin_ids():
    return ({p.parent.name for p in (BASE / "rules").glob("*/rule.json")},
            {p.stem for p in (BASE / "modules").glob("*.json")})


def check_id(key):
    if not isinstance(key, str) or not re.fullmatch("[a-z][a-z0-9_-]{0,31}", key) or key in RESERVED:
        raise ValueError(f"无效或保留的 ID {key!r}")
    return key


def fields(data, keys, where):
    if not isinstance(data, dict) or set(data) != keys:
        raise ValueError(f"{where} 字段应为 {', '.join(sorted(keys))}")


def check_text(value, where):
    if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 for c in value):
        raise ValueError(f"{where} 应为非空单行文字")


def check_module(m):
    fields(m, FIELDS, "模块")
    key = check_id(m["id"])
    expected = {key} if key in BASIC else (BASIC | {"content"} if key not in builtin_ids()[1] else {"content"})
    if not isinstance(m["type"], str) or m["type"] not in expected:
        raise ValueError(f"{key} 模块类型不正确")
    for name in ("name", "cue"):
        check_text(m[name], key + "." + name)
    label = m["label"]
    fields(label, {"mode", "value"}, key + ".label")
    if label["mode"] not in ("source", "default", "hidden", "fixed") or not isinstance(label["value"], str):
        raise ValueError(f"{key} 标签设置无效")
    if label["value"] or label["mode"] in ("default", "fixed"):
        check_text(label["value"], key + ".label")
    template = m["template"]
    if m["layout"] not in LAYOUTS or not isinstance(template, str):
        raise ValueError(f"{key} 排版设置无效")
    if template or m["layout"] == "template":
        rest = template.replace("{{label}}", "").replace("{{body}}", "")
        if (template.count("{{body}}") != 1 or template.count("{{label}}") > 1 or "{{" in rest or "}}" in rest
                or "\0" in template or re.search(r"<!--|<\s*/?[a-zA-Z]|!\[|\]\(", template)):
            raise ValueError(f"{key} 模板须含一个 {{{{body}}}}，可含一个 {{{{label}}}}，不支持 HTML、链接、图片或其他变量")
    examples = m["examples"]
    if not isinstance(examples, list) or not examples or not all(
            (key == "text" and isinstance(block, str)) or
            (isinstance(block, dict) and key in block) for block in examples):
        raise ValueError(f"{key} 需要本模块的示例块数组")


def check_header(rule, extra):
    keys = {"version", "id", "name", "modules", "color", extra}
    if isinstance(rule, dict) and "agent_document" in rule:
        keys.add("agent_document")
    fields(rule, keys, "规则")
    check_id(rule["id"])
    if "agent_document" in rule:
        if rule["id"] in builtin_ids()[0] or rule.get("builtin"):
            raise ValueError("内置规则的 Agent 文档只读，请先复刻规则")
        text = rule["agent_document"]
        if not isinstance(text, str) or not text.strip() or "\0" in text:
            raise ValueError("Agent 文档不能为空。如需使用默认内容，请恢复自动生成")
    check_text(rule["name"], "规则名")
    if type(rule["version"]) is not int or rule["version"] != 3 or rule["color"] not in ("default", "markers", "none"):
        raise ValueError("规则格式版本 version 必须为整数 3，color 必须为 default、markers 或 none")
    if not isinstance(rule["modules"], list):
        raise ValueError("modules 必须是数组")


def validate_profile(profile):
    check_header(profile, "builtin")
    if type(profile["builtin"]) is not bool:
        raise ValueError("builtin 必须为布尔值")
    seen = set()
    for m in profile["modules"]:
        check_module(m)
        if m["id"] in seen:
            raise ValueError(f"重复模块 {m['id']}")
        seen.add(m["id"])
    if "text" not in seen:
        raise ValueError("规则须包含 text")
    return profile


def resolve(rule, modules):
    check_header(rule, "overrides")
    overrides = rule["overrides"]
    items = []
    if not isinstance(overrides, dict) or any(k not in rule["modules"] for k in overrides):
        raise ValueError("overrides 只能修改已启用模块")
    for key in rule["modules"]:
        check_id(key)
        if key not in modules:
            raise ValueError(f"未找到模块 {key}")
        m = modules[key]
        check_module(m)
        patch = overrides.get(key, {})
        if m["id"] != key or not isinstance(patch, dict) or set(patch) - (FIELDS - {"id", "type"}):
            raise ValueError(f"{key} 引用或覆盖无效")
        items.append(copy.deepcopy({**m, **patch}))
    profile = dict(version=3, id=rule["id"], name=rule["name"], color=rule["color"],
                   builtin=rule["id"] in builtin_ids()[0], modules=items)
    if "agent_document" in rule:
        profile["agent_document"] = rule["agent_document"]
    return validate_profile(profile)


def library(root=None):
    from document import parse
    data = {"rules": {}, "modules": {}}
    for base in (BASE, user_root(root)):
        for group, pattern in (("modules", "*.json"), ("rules", "*/rule.json")):
            for path in sorted((base / group).glob(pattern)):
                item = parse(path.read_text(encoding="utf-8-sig"))
                key = check_id(path.stem if group == "modules" else path.parent.name)
                if not isinstance(item, dict) or item.get("id") != key or key in data[group]:
                    raise ValueError(f"ID 重复或与路径不符 {path}")
                if group == "modules":
                    check_module(item)
                data[group][key] = item
    return data


def load_rule(id, root=None):
    data = library(root)
    if check_id(id) not in data["rules"]:
        raise ValueError(f"未找到规则 {id}")
    return resolve(data["rules"][id], data["modules"])


def delete_rule(id, root=None, *, expected=None):
    """Move a single user rule out of the library. Shared modules and snapshots stay put."""
    from document import parse
    if check_id(id) in builtin_ids()[0]:
        raise ValueError("内置规则只读，不能删除")
    base = user_root(root)
    folder = base / "rules" / id
    trash = base / "trash"
    for path in (folder.parent, folder, trash):
        if path.is_relative_to(BASE) or path.is_symlink() or path.resolve() != path:
            raise ValueError(f"规则目录必须在独立用户库内且不可使用链接 {path}")
    source = folder / "rule.json"
    if not folder.is_dir() or not source.is_file():
        raise ValueError(f"未找到用户规则 {id}")
    for path in folder.iterdir():
        if (path.name not in {"rule.json", "RULE.md", "GUIDE.md", "schema.json"}
                or path.is_symlink() or path.resolve() != path or not path.is_file()):
            raise ValueError(f"规则目录包含额外文件或链接，请先检查 {path}")
    saved = parse(source.read_text(encoding="utf-8-sig"))
    check_header(saved, "overrides")
    if saved["id"] != id or (expected is not None and expected != saved):
        raise ValueError("规则已变化，请刷新后重新确认")
    trash.mkdir(exist_ok=True)
    backup = trash / f"{id}-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}"
    return folder.rename(backup)


def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def write_file(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    f = tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf8", newline="\n", delete=False)
    try:
        with f:
            f.write(value)
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def check_examples(profile, modules):
    from document import Page
    for m in modules:
        for block in m["examples"]:
            try:
                Page([block], profile, 1)
            except ValueError as exc:
                raise ValueError(f"{m['id']} 示例无效 · {exc}") from exc


def artifacts(profile):
    import page_schema
    validate_profile(profile)
    check_examples(profile, profile["modules"])
    return {"RULE.md": page_schema.instructions(profile), "GUIDE.md": page_schema.instructions(profile, full=True),
            "schema.json": dump(page_schema.schema(profile))}


def save_rule(raw_rule, custom_modules, root=None):
    base = user_root(root)
    check_header(raw_rule, "overrides")
    rid = raw_rule["id"]
    rules, modules = builtin_ids()
    if not isinstance(custom_modules, dict) or rid in rules or modules.intersection(custom_modules):
        raise ValueError("内置规则和模块只读，请使用新 ID 和自定义模块对象")
    data = library(base)
    files = {}
    for key, m in custom_modules.items():
        check_module(m)
        if check_id(key) != m["id"]:
            raise ValueError(f"模块 ID 不一致 {key}")
        files[base / "modules" / (key + ".json")] = dump(m)
    data["modules"].update(custom_modules)
    if custom_modules:
        # A module may be unused or have its examples overridden in every current rule.
        check_examples(dict(raw_rule, modules=list(data["modules"].values())), custom_modules.values())
    data["rules"][rid] = raw_rule
    files[base / "rules" / rid / "rule.json"] = dump(raw_rule)
    for key, rule in data["rules"].items():
        if key == rid or (key not in rules and any(k in rule["modules"] for k in custom_modules)):
            profile = resolve(rule, data["modules"])
            for name, value in artifacts(profile).items():
                files[base / "rules" / key / name] = value
    for path in files:
        if not path.resolve().is_relative_to(base) or path.resolve().is_relative_to(BASE):
            raise ValueError(f"用户库必须独立于技能目录 {path}")
    for path, value in files.items():
        write_file(path, value)
    return resolve(raw_rule, data["modules"])
