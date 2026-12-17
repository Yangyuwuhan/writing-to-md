"""Project-scoped JSON instructions. Only --full builds the machine schema."""
from document import BASE, INK_VALUES, key_for
from rulebook import catalog, resolve_label


TABLE_SAMPLES = {
    "pipe": ("管道表，空格保留分隔符，出稿补 -", "|项目|甲|乙|\n|数量|2||"),
    "mermaid": ("只录原稿已有箭头，写静态 Mermaid 流程图", "flowchart TD\nA[开始] --> B{通过}\nB -->|是| C[结束]"),
    "html": ("合并格用 HTML rowspan / colspan，勿写样式", '<table><tr><th colspan="2">甲</th></tr><tr><td>1</td><td>2</td></tr></table>'),
    "image": ("原图千分比坐标 [左,上,右,下]，裁后复核边缘", [100, 150, 900, 680]),
    "auto": ("普通表用管道源码或二维数组。分布律用 array，流程用 flowchart，合并用 HTML，难辨用坐标裁图", "类别|值\n甲|$x$"),
    "array": ("数学数组，首行下加横线，分布律首列右加竖线。单字母和数值可简写，其余格用行内公式", "$X$|$0$\n$P$|$1$"),
    "linear": ("按行展开，首行为列名", "类别|值\n甲|$x$"),
}


def table_guide(kind):
    cue, example = TABLE_SAMPLES[kind]
    if kind == "array":
        example = r"\begin{array}{c|cc}X&0&1\\\hline P&\frac13&\frac23\end{array}"
    return {"table": {"cue": cue, "example": {"table": example}}}


def select(rule, requested):
    items = catalog(rule)
    active = {key_for(k): items[k] for k in rule["enabled"]}
    keys = list(dict.fromkeys(requested or [*BASE, *active]))
    for k in keys:
        if k not in BASE and k not in active:
            raise ValueError(f"{k} 未启用或不存在，请先检查项目规则")
    return keys, active


def guide(rule, requested=()):
    if requested and "color" in requested:
        other = [k for k in requested if k != "color"]
        details = guide(rule, other) if other else {}
        details["color"] = {"mode": rule["options"]["color"], "ink": list(INK_VALUES),
                            "cue": "普通笔色省略，整块用 ink，局部在原位标记。default 恢复正文色",
                            "example": {"text": "由【blue:定义】可得 $x=2$。", "ink": "red"}}
        return details
    keys, active = select(rule, requested)
    mode = rule["options"]["table"]
    if not requested:
        names = {k: item["title"] for k, item in active.items()}
        cues = {k: v["cue"] for k, v in active.items()
                if v["cue"] and (k.lstrip("@") in rule["modules"]
                                 or "cue" in rule["overrides"].get(k.lstrip("@"), {}))}
        defaults = {k: v for k in active if (v := resolve_label(rule, k.lstrip("@"), None))}
        return {"page": "JSON 数组。普通段落写字符串，结构块如 {\"heading\":\"标题\"}，同 defaults 省略 label，其他标签照录。无标签但有默认时写空串。普通笔色省略",
                "base": list(BASE), "table": mode, "color": rule["options"]["color"], "modules": names, **({"defaults": defaults} if defaults else {}), **({"cues": cues} if cues else {})}
    examples = {
        "heading": {"heading": "五、组合"},
        "text": {"text": "条件【blue:$x>0$】"},
        "math": {"math": r"\frac{a}{b}", "ink": "red"},
        "table": {"table": TABLE_SAMPLES[mode][1]},
        "image": {"image": [100, 150, 840, 720]},
    }
    hints = {"heading": f"可选 level 2–4，默认 {rule['options']['headingLevel']}", "text": "整块同色用 ink，局部色直接标在原位置",
             "math": "单独公式，无美元符号。反斜线双写，局部色如 a+【red:b】",
             "table": TABLE_SAMPLES[mode][0],
             "image": "原图左、上、右、下坐标，0–1000 整数。自动裁图，可用 label 记录原图注"}
    return {k: {"cue": hints[k], "example": examples[k]} if k in BASE else
            {"cue": active[k]["cue"], "example": {k: "原文"},
             "label": rule["labels"].get(k.lstrip("@"), {"mode": "source"})}
            for k in keys}


def schema(rule, requested=()):
    """Structural contract. Runtime adds page, math and table consistency checks."""
    if requested and "color" in requested:
        requested = [k for k in requested if k != "color"] or ["text"]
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
    box = dict(array({"type": "integer", "minimum": 0, "maximum": 1000}, 4), maxItems=4)
    branches = [text]
    for k in keys:
        attrs = dict(meta)
        if k in active:
            value = {"oneOf": [text, array({"$ref": "#/$defs/block"})]}
        elif k == "table":
            value = {"oneOf": [text, array(array(cell), 2), box]}
        elif k == "image":
            value = box
            del attrs["ink"]
        else:
            value = rich
            if k == "heading":
                attrs["level"] = {"enum": [2, 3, 4]}
        branch = obj(k, value, attrs)
        if k == "table":
            branch["description"] = TABLE_SAMPLES[rule["options"]["table"]][0]
        if k in active:
            branch["description"] = active[k]["cue"]
            default = resolve_label(rule, k.lstrip("@"), None)
            if default:
                branch["properties"]["label"] = {"type":"string", "description":f"省略显示「{default}」，空串隐藏"}
        branches.append(branch)
    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "$defs": {"block": {"oneOf": branches}}, **array({"$ref": "#/$defs/block"}, 0)}
