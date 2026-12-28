"""One compact agent reference, reader guide and machine schema per profile."""
import json
from document import INK_VALUES

MODES = {"source": "照录", "default": "默认", "hidden": "隐藏", "fixed": "固定"}
LAYOUT = {"plain": "普通", "bold": "标签加粗", "heading": "标题", "quote": "引用",
          "alert": "提示框", "template": "自定义模板"}
COLORS = {"default": "显示原色", "markers": "保留颜色标记", "none": "去除颜色"}


def describe(m):
    label = m["label"]
    return MODES[label["mode"]] + ("「" + label["value"] + "」" if label["mode"] in ("fixed", "default") else "")


SHAPES = {
    "text": "字符串。正文也可以直接作为数组中的字符串。只有完全无法辨认并附有 doubt 时，正文才可为空。",
    "heading": "单行字符串，可附 2、3 或 4 级的 level。",
    "content": "一段字符串，或由一个以上已启用的子块组成的数组。",
    "image": "四个整数 [左, 上, 右, 下]，范围 0–1000，左小于右，上小于下。",
    "table": "一份完整源码字符串，或由四个整数构成的裁图框。",
}


def instructions(profile, full=False):
    if not full and "agent_document" in profile:
        return profile["agent_document"].replace("\r\n", "\n").replace("\r", "\n")
    ids = {m["type"] for m in profile["modules"]}
    lines = ["# " + profile["name"] + (" · 使用指南" if full else " · 转录规则"), "",
             "每页提交一个 JSON 数组，按原稿顺序录入，空白页写 []。普通正文直接写字符串，无匹配模块时回退 text。数学直接写在文本中。",
             "连续转录时复用刚看过的上一页原图。选页或分工的起点、跳页、上下文丢失时，有前页就先补看紧邻的上一张原稿。上一页仅供判断衔接，只转录当前页。",
             "对象只放一个模块键，可附 label、ink、doubt。text 的值是字符串。语义模块的值可以是字符串或非空子块数组。",
             "原稿标签与默认相同可省略 label，不同则照录。原稿无标签而模块有默认标签时写 \"label\":\"\"。",
             '接续上页时，仅在本页顶层第一个正文或语义块加 `"continuation":true`。续写块不补标签，原稿有标签时务必写 label。',
             "整块笔色用 ink，局部用【【red:内容】】。可选 " + "、".join(INK_VALUES) + "，default 恢复正文色。",
             "下划线、荧光笔或方框表示的文字强调统一写成 `**文字**`，公式内部不加 Markdown 星号。",
             '疑点、涂改与原读法只记在所属块的 doubt 字符串。完全无法辨认时用 `{"text":"","doubt":"位置与说明"}`。普通问号照录，禁用 old 和 `**?**` 占位。',
             "有 doubt 且能定位时，可在同一块加 doubt_box，按当前整页比例写 [左,上,右,下]，四个整数 0–1000。"]
    if any(m["id"] == "annotation" for m in profile["modules"]):
        lines.extend([
            "箭头旁批紧跟所指块，放在同一数组内。连续多条可指向同一块。target 用一行照录能唯一定位的原词或数学子式，如 `闭区间` 或 `$h^2$`，不带笔色标记。",
            "带 target 时 annotation 只写字符串，原有标签写入 label，省略不补标签。块公式中的目标也只用一对 `$` 包围。程序自动生成脚注，标号放在公式外。",
            "普通旁批省略 target。箭头指向不清时也省略 target，把疑点写进 doubt，不猜指向。"])
        if not full:
            lines.append('示例 `["在闭区间上连续。",{"annotation":"不能漏！","target":"闭区间"}]`。')
    if "heading" in ids:
        lines.append("heading 用单行字符串，level 可选 2、3、4，默认 2。")
    if "image" in ids or "table" in ids:
        lines.append("裁图写 [左,上,右,下]，按原页宽高换算为 0–1000 整数。")
    if "table" in ids:
        lines.append("table 只收完整管道表、array、静态 Mermaid、HTML 表格源码字符串或裁图坐标。")
    lines.extend(["禁用 math、figure、片段对象与二维数组。", ""])
    if full:
        lines.extend(["## 如何阅读示例", "",
                      "每组示例都是可独立提交的一页。按原稿选用模块，示例中的文字仅演示格式。JSON 中换行写成 `\\n`，反斜线写成 `\\\\`。",
                      "标签照录时按原稿填写，隐藏时不显示，固定时使用指定文字。空字符串始终隐藏标签。",
                      "标签加粗和标题排版改变标签样式。引用或提示框作用于整个块。子块沿用外层笔色，局部可用 default 恢复正文色。",
                      "一段有多个部分时，可将语义模块的值写成数组，按顺序放入段落或已启用的模块。最多嵌套 12 层。",
                      "本规则出稿时" + COLORS[profile["color"]] + "。doubt 留给复核，正文只写可靠内容。",
                      "schema.json 可检查块结构。坐标顺序、表格源码和笔色范围等还需通过实际渲染检查。", ""])
        lines.extend([
            "## 跨页续写与疑点定位", "",
            "先比对上页末尾和本页开头。遇到跨页段落、解答或证明，只写本页部分。不要重复上页文字、补写题干或合并两页。无法确认是否续写时用 doubt 说明。",
            "续写标记只影响首块的标签。若本页写了「续」等标记，用 label 照录。疑点框可选，按当前页左上角为原点，左小于右、上小于下。框只用于定位，不计入正文裁图。", "",
            "```json", '[{"text":"再取两边的极限。","continuation":true,"doubt":"末字较淡","doubt_box":[340,40,420,95]}]', "```", "",
            "## 文字、笔色与疑点", "",
            "整块和子块都可用 ink。局部标记能包住一句含公式的话，也可仅包住公式中的一个项。局部标记不要相互嵌套。",
            "默认输出使用 HTML span 处理文字，用 LaTeX textcolor 处理公式。default 恢复普通色。若恢复范围处在分式等分组内部，使用黑色以保留公式结构。",
            "markers 保留双层标记，便于后期排版。none 仅从成稿去掉笔色。两者都保留 JSON 中的原始标注。",
            "涂改后能读清的文字写入正文，位置、原读法和多个疑点合并到同一块的 doubt。不要将缺字两侧的数字或算式拼成新的结论。需要时将断开的片段记入说明。",
            "每个含 doubt 的块计一项，页号与块路径进入 work/review.md。普通问号和加粗问号保持正文含义。", ""])
        if "table" in ids:
            lines.extend([
                "## 表格选择", "",
                "优先照录。管道表包含表头与分隔行，空格、短横线和零分别保留。数学表使用 array。合并格可使用 table、thead、tbody、tr、th、td、br 和 rowspan、colspan。单元格内的公式显示取决于阅读器。",
                "静态 Mermaid 只接收 flowchart 或 graph，不含脚本、链接及自定义样式。复杂走线、无法辨识的合并关系或目标阅读器不支持时，使用裁图并单独转录图注。", ""])
        lines.extend([
            "## 自定义规则", "",
            "在工作台的「规则与模块」中复刻规则，或新建仅含 text 的规则。添加模块时可直接引用，也可复刻为独立 ID。局部覆盖只影响本规则，编辑共享模块会更新引用它的用户规则。",
            "识别提示帮助 Agent 决定何时选用模块。标签可沿用原稿、设置缺省值、隐藏或固定。模板应包含一次 {{body}}，可包含一次 {{label}}。缺少标签而模板引用标签时，直接输出正文。",
            "在 JSON 页试排后保存。试排稿只用于预览。保存会重新生成两份文档及 schema.json。既有项目使用启动时的规则快照。",
            "命令行可用 python scripts/rules.py clone " + profile["id"] +
            " my_copy 创建副本。修改用户库中的模块或规则定义后，用 python scripts/build_rules.py --rule my_copy 重新构建。", ""])
    for m in profile["modules"]:
        key = m["id"]
        prefix = "无 target 时" if key == "annotation" else ""
        if full:
            lines.extend([f"## {m['name']} · {key}", "", m["cue"],
                          SHAPES[m["type"]], f"{prefix}标签{describe(m)}，排版为{LAYOUT[m['layout']]}。", ""])
            if m["layout"] == "template":
                lines.extend(["~~~", m["template"], "~~~", ""])
            lines.extend(["```json", json.dumps(m["examples"], ensure_ascii=False, indent=2), "```", ""])
            if key == "annotation":
                lines.extend([
                    "箭头指向某一项时，脚注保留该项和批注原话。不要把标号插进 LaTeX。", "",
                    "```json", "[", '  "$$4h+h^2$$",',
                    '  {"annotation":"别把这一项丢了！","target":"$h^2$","ink":"red"}',
                    "]", "```", ""])
        else:
            hint = SHAPES[m["type"]] if m["type"] not in ("content", key) else ""
            lines.append(f"- {key}（{prefix}{describe(m)}）{m['cue']}{hint}")
    if not full:
        lines.extend(["", "```json", json.dumps([m["examples"][0] for m in profile["modules"]],
                                               ensure_ascii=False, separators=(",", ":")), "```", ""])
    return "\n".join(lines)


def schema(profile):
    ref = {"$ref": "#/$defs/block"}
    following = {"$ref": "#/$defs/following"}
    text = {"type": "string", "pattern": r"\S"}
    line = {**text, "not": {"pattern": "[\\r\\n]"}}
    box = {"type": "array", "minItems": 4, "maxItems": 4,
           "items": {"type": "integer", "minimum": 0, "maximum": 1000}}
    values = {"image": box, "table": {"oneOf": [text, box]},
              "content": {"oneOf": [text, {"type": "array", "minItems": 1, "items": following}]},
              "heading": line,
              "text": {"anyOf": [text, {"const": ""}]}}
    branches = [text]
    for m in profile["modules"]:
        key, kind = m["id"], m["type"]
        props = {key: values[kind], "label": {"type": "string", "pattern": r"^[^\r\n]*$", "description": describe(m)},
                 "ink": {"enum": list(INK_VALUES)}, "doubt": text}
        branch = {"type": "object", "description": m["cue"], "required": [key],
                  "properties": props, "additionalProperties": False}
        if key != "doubt_box":
            props["doubt_box"] = {"$ref": "#/$defs/doubtBox"}
            branch["dependentRequired"] = {"doubt_box": ["doubt"]}
        if key != "continuation" and kind in ("content", "text"):
            props["continuation"] = {"const": True}
        if kind == "heading":
            props["level"] = {"enum": [2, 3, 4]}
        if kind == "text":
            branch.update({"if": {"properties": {key: {"const": ""}}}, "then": {"required": ["doubt"]}})
        if key == "annotation":
            props["target"] = {**line, "description": "同一数组中前一块的原词或数学子式，如 $h^2$。连续多条可指向同一块。"}
            props["label"]["description"] = f"无 target 时{describe(m)}。有 target 时照录原标签，省略不补标签。"
            branch.update({"if": {"required": ["target"]}, "then": {"properties": {key: text}}})
        branches.append(branch)
    # Only the first top-level block may be a continuation. A custom module
    # whose ID is "continuation" still accepts its normal non-boolean value.
    continuation_flag = {"type": "object", "required": ["continuation"],
                         "properties": {"continuation": {"const": True}}}
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": profile["name"],
            "type": "array", "prefixItems": [ref], "items": following,
            "$defs": {"block": {"oneOf": branches}, "following": {**ref, "not": continuation_flag},
                      "doubtBox": {**box, "description": "当前页疑点区域，按整页比例填写左、上、右、下"}}}
