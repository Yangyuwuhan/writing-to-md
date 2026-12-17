"""Rule schema and scene defaults. Shared by CLI, Studio and the renderer."""
import json
from pathlib import Path
import re

CATALOG = json.loads((Path(__file__).resolve().parents[1] / "assets/modules.json").read_text(encoding="utf8"))
CHOICES = {"reader": ("basic", "math", "enhanced"), "table": ("auto", "pipe", "mermaid", "html", "image", "array", "linear"),
           "color": ("block", "markers", "none", "full")}
LAYOUTS = ("plain", "bold", "heading", "quote", "alert", "template")
BASE = dict(color="block", table="auto", reader="math", font=16, level=4, headingLevel=2)
LEGACY = {"question", "solution", "annotation", "note", "supplement", "summary", "figure"}
DEFAULTS = {k: "inherit" if v["parent"] else "bold" for k, v in CATALOG.items()}
DEFAULTS.update(question="heading", annotation="quote", summary="bold", figure="plain",
                meeting="heading", date="heading", journal="heading", excerpt="quote")
# Keep the v1 public constants for existing callers and frozen benchmark controls.
PRESETS = {
    "学术": dict(BASE, **{k: DEFAULTS[k] for k in CATALOG if k in LEGACY}),
}
PRESETS["简洁"] = dict(PRESETS["学术"], question="bold", annotation="plain",
                     summary="plain", color="none", table="linear")
PRESETS["彩笔"] = dict(PRESETS["学术"], color="full", reader="enhanced", note="alert",
                     summary="heading", figure="quote")
SCENES = {"学术": "笔记", "办公": "办公", "日记": "日记", "杂记": "杂记",
          "记事本": "记事本", "简洁": "笔记", "彩笔": "笔记"}
SCENE_OPTIONS = {
    "办公": dict(level=2, action="bold", decision="quote"),
    "日记": dict(level=2, font=18, color="none", mood="plain"),
    "杂记": dict(level=3, idea="heading"),
    "记事本": dict(color="none", reader="basic", annotation="plain", checklist="heading", level=3),
}
ID = re.compile(r"[a-z][a-z0-9_-]{0,31}")
FIELDS = {"name", "version", "enabled", "modules", "templates", "options", "overrides", "labels"}
DEFAULT_LABELS = dict(solution="解", annotation="提示", note="注意", supplement="补充",
                      summary="总结", definition="定义", proof="证", theorem="定理",
                      pitfall="易错点", decision="决议", action="行动项", agenda="议程",
                      mood="心情", reflection="回顾", idea="灵感", source="出处", reminder="提醒")


def resolve_label(rule, key, original):
    """None means omitted. An explicit empty string always suppresses the label."""
    if original == "" or key not in rule["enabled"]:
        return original or ""
    setting = rule.get("labels", {}).get(key, {})
    mode = setting.get("mode", "source")
    if mode == "hidden":
        return ""
    if mode == "fixed" or (mode == "default" and original is None):
        return setting["value"]
    return original or ""



def mapping(data, where):
    if not isinstance(data, dict) or not all(isinstance(k, str) for k in data):
        raise ValueError(f"{where} 必须是 JSON 对象")
    return data


def check_text(s, what, limit=160, *, multiline=False, optional=False):
    if (not isinstance(s, str) or len(s) > limit or not optional and not s.strip()
            or "\0" in s or not multiline and ("\n" in s or "\r" in s or "-->" in s or "<!--" in s)):
        raise ValueError(f"{what} 内容无效，最多 {limit} 字符")
    return s


def spec(key, data):
    if set(mapping(data, key)) - {"title", "example", "cue", "parent", "group"}:
        raise ValueError(f"{key} 存在未知属性")
    title = check_text(data.get("title"), key)
    parent = check_text(data.get("parent", "annotation"), f"{key}.parent", optional=True)
    cue = check_text(data.get("cue", ""), f"{key}.cue", 500, optional=True)
    group = check_text(data.get("group", "自定义"), f"{key}.group")
    default = f"<!-- wtm:{key} {title} -->\n示例正文\n<!-- /wtm:{key} -->"
    example = check_text(data.get("example", default), f"{key}.example", 20000, multiline=True, optional=True)
    return dict(title=title, parent=parent, cue=cue, group=group, example=example)


def catalog(rule):
    items = {k: {**v, **rule["overrides"].get(k, {})} for k, v in CATALOG.items()}
    return {**items, **rule["modules"]}


def ancestors(items, key):
    seen = set()
    while key:
        if key not in items or key in seen:
            raise ValueError(f"模块不存在或存在循环继承：{key}")
        seen.add(key)
        yield key
        key = items[key]["parent"]


def profile(data):
    """Validate, migrate legacy profiles and resolve one portable snapshot."""
    mapping(data, "规则")
    if not data:
        return preset("学术")
    if set(data) - FIELDS:
        raise ValueError(f"未知规则字段：{sorted(set(data) - FIELDS)}")
    version = data.get("version", 1)
    if type(version) is not int or version not in (1, 2):
        raise ValueError("仅支持版本 1 或 2")
    name = check_text(data.get("name", "学术"), "规则名称")
    custom, overrides = {}, {}
    for k, v in mapping(data.get("modules", {}), "modules").items():
        if not ID.fullmatch(k) or k in CATALOG or k in BASE or k in ("constructor", "prototype"):
            raise ValueError(f"无效或重复的模块名 {k}")
        custom[k] = spec(k, {"title": v} if isinstance(v, str) else v)
    for k, v in mapping(data.get("overrides", {}), "overrides").items():
        if k not in CATALOG:
            raise ValueError(f"无法修改未知内置模块 {k}")
        spec(k, {**CATALOG[k], **mapping(v, k)})
        overrides[k] = dict(v)
    rule = dict(version=2, name=name, modules=custom, overrides=overrides)
    items = catalog(rule)
    options = {**BASE, **DEFAULTS, **{k: "inherit" if v["parent"] else "plain" for k, v in custom.items()}}
    for k in items:
        list(ancestors(items, k))
    # Earlier project snapshots omitted labels and must keep source-only behavior.
    labels = {}
    for k, setting in mapping(data.get("labels", {}), "labels").items():
        if k not in items or set(mapping(setting, k)) - {"mode", "value"}:
            raise ValueError(f"{k} 标签配置无效")
        mode = setting.get("mode", "default")
        if mode not in ("source", "default", "fixed", "hidden"):
            raise ValueError(f"{k} 标签策略无效")
        value = check_text(setting.get("value", ""), f"labels.{k}", optional=mode in ("source", "hidden"))
        if any(c in value for c in "<>\t$\x60") or "【" in value or "![" in value:
            raise ValueError(f"{k} 默认标签请使用普通文字")
        labels[k] = dict(mode=mode, value=value)
    rule["labels"] = labels
    opts = mapping(data.get("options", {}), "options")
    if set(opts) - set(options):
        raise ValueError(f"未知选项 {sorted(set(opts) - set(options))}")
    options.update(opts)
    # Read old snapshots without exposing the retired option in new rules.
    if options["table"] == "grid":
        options["table"] = "array"
    if options["color"] == "text":
        options["color"] = "block"
    for k, bounds in {"level": (2, 4), "headingLevel": (2, 4), "font": (12, 24)}.items():
        if type(options[k]) is not int or not bounds[0] <= options[k] <= bounds[1]:
            raise ValueError(f"{k} 必须为 {bounds[0]} 至 {bounds[1]} 的整数")
    for k, values in CHOICES.items():
        if options[k] not in values:
            raise ValueError(f"无效的 {k} 选项")
    templates = mapping(data.get("templates", {}), "templates")
    for k, template in templates.items():
        check_text(template, k, 5000, multiline=True)
        if (k not in items or any(template.count(t) != 1 for t in ("{{label}}", "{{body}}"))
                or "<" in template or "{{" in re.sub(r"{{(label|body)}}", "", template)):
            raise ValueError(f"{k} 模板须各含一次 {{{{label}}}}、{{{{body}}}}，不支持 HTML 和其他变量")
    for k, item in items.items():
        mode = options[k]
        if mode not in LAYOUTS and not (mode == "inherit" and item["parent"]):
            raise ValueError(f"{k} 的排版或继承设置无效")
        if mode == "template" and k not in templates:
            raise ValueError(f"{k} 缺少自定义模板")
    enabled = data.get("enabled", list(items))
    if not isinstance(enabled, list) or any(not isinstance(k, str) or k not in items for k in enabled):
        raise ValueError("enabled 必须是已定义模块的标识列表")
    selected = {part for k in enabled for part in ancestors(items, k)}
    rule.update(options=options, enabled=[k for k in items if k in selected], templates=dict(templates))
    return rule


def preset(name):
    if name not in SCENES:
        raise ValueError(f"未知预设 {name}")
    return profile(dict(name=name, labels={k: dict(mode="default", value=v) for k, v in DEFAULT_LABELS.items()},
                        options=PRESETS.get(name, SCENE_OPTIONS.get(name)),
                        enabled=[k for k, v in CATALOG.items() if v["group"] in ("通用", SCENES[name])]))


def load(path):
    return profile(json.loads(path.read_text(encoding="utf-8-sig"))) if path else preset("学术")
