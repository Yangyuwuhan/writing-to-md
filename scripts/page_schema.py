"""Project-scoped JSON instructions. Only --full builds the machine schema."""
from document import BASE, INK_VALUES, key_for
from rulebook import catalog, resolve_label


def select(rule, requested):
    items = catalog(rule)
    active = {key_for(k): items[k] for k in rule["enabled"]}
    keys = list(dict.fromkeys(requested or [*BASE, *active]))
    for k in keys:
        if k not in BASE and k not in active:
            raise ValueError(f"{k} 未启用或不存在，请先检查项目规则")
    return keys, active


def guide(rule, requested=()):
    keys, active = select(rule, requested)
    if not requested:
        names = {k: item["title"] for k, item in active.items()}
        cues = {k: v["cue"] for k, v in active.items()
                if v["cue"] and (k.lstrip("@") in rule["modules"]
                                 or "cue" in rule["overrides"].get(k.lstrip("@"), {}))}
        defaults = {k: v for k in active if (v := resolve_label(rule, k.lstrip("@"), None))}
        return {"page": "JSON 数组。普通段落写字符串，结构块如 {\"heading\":\"标题\"}，同 defaults 省略 label，其他标签照录。无标签但有默认时写空串。普通笔色省略",
                "base": list(BASE), "modules": names, **({"defaults": defaults} if defaults else {}), **({"cues": cues} if cues else {})}
    examples = {
        "heading": {"heading": "五、组合"},
        "text": {"text": "条件【blue:$x>0$】"},
        "math": {"math": r"\frac{a}{b}", "ink": "red"},
        "table": {"table": [["", "乙"], ["$X$", "$2$"]]},
        "image": {"image": [100, 150, 840, 720]},
    }
    hints = {"heading": f"可选 level 2–4，默认 {rule['options']['headingLevel']}", "text": "整块同色用 ink，局部色直接标在原位置",
             "math": "单独公式，无美元符号。反斜线双写，局部色如 a+【red:b】",
             "table": "二维等宽字符串数组，第一行为表头。空格用空字符串，局部彩字留在原格，如 正文【red:旁注】，合并说明紧接表后写一次",
             "image": "原图左、上、右、下坐标，0–1000 整数。自动裁图，可用 label 记录原图注"}
    return {k: {"cue": hints[k], "example": examples[k]} if k in BASE else
            {"cue": active[k]["cue"], "example": {k: "原文"},
             "label": rule["labels"].get(k.lstrip("@"), {"mode": "source"})}
            for k in keys}


def schema(rule, requested=()):
    """Structural contract. Runtime adds page, math and table consistency checks."""
    keys, active = select(rule, requested)
    text = {"type": "string", "minLength": 1}
    ink = {"enum": list(INK_VALUES)}
    meta = {"label": {"type": "string"}, "ink": ink, "doubt": text, "old": text}

    def obj(key, value, attrs):
        return {"type": "object", "properties": {key: value, **attrs},
                "required": [key], "additionalProperties": False}

    def array(item, n=1):
        return {"type": "array", "items": item, "minItems": n}

    piece = obj("text", text, {"ink": ink})
    rich = {"oneOf": [text, array({"oneOf": [text, piece]})]}
    cell = {"oneOf": [{"type": "string"}, piece, rich["oneOf"][1]]}
    branches = [text]
    for k in keys:
        attrs = dict(meta)
        if k in active:
            value = {"oneOf": [text, array({"$ref": "#/$defs/block"})]}
        elif k == "table":
            value = array(array(cell), 2)
        elif k == "image":
            value = dict(array({"type": "integer", "minimum": 0, "maximum": 1000}, 4), maxItems=4)
            del attrs["ink"]
        else:
            value = rich
            if k == "heading":
                attrs["level"] = {"enum": [2, 3, 4]}
        branch = obj(k, value, attrs)
        if k in active:
            branch["description"] = active[k]["cue"]
            default = resolve_label(rule, k.lstrip("@"), None)
            if default:
                branch["properties"]["label"] = {"type":"string", "description":f"省略显示「{default}」，空串隐藏"}
        branches.append(branch)
    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "$defs": {"block": {"oneOf": branches}}, **array({"$ref": "#/$defs/block"}, 0)}
