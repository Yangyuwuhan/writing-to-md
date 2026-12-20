# 规则、模块和交付格式

## 一份规则对应三种读者

Agent 读取项目中的 `rule/RULE.md`。用户查 `GUIDE.md`，每个模块都附可运行的一页示例。支持结构化输出的宿主可选 `schema.json`，它使用 JSON Schema 2020-12。完整校验还会检查坐标顺序、笔色边界、表格源码与模板效果。规则入口见[学习](../rules/study/GUIDE.md)和[日常](../rules/daily/GUIDE.md)。

单页输入为 UTF-8 JSON 数组。普通正文直接写字符串。需要标签、笔色或存疑说明时用带模块名的对象。语义块可含子块，按阅读顺序记录。没有与原稿匹配的语义块时用 text。段内和多行公式保留在字符串中。原稿中的问号保留原意。整行无法辨认时可写 `{"text":"","doubt":"第二行字迹模糊"}`。

同一个对象只有一个模块键。label、ink、doubt 都可省略，标题类型额外允许 level。原稿标签与默认值相同可省略，标签为空字符串表示明确不显示。未填颜色继承父块的笔色，最外层为普通笔色。局部标记如 `【【red:因数】】`。当背景颜色或阅读器影响显示时，仍可从原始数组恢复笔色。

## 自定义规则

运行 `python scripts/studio.py --open`。在工作室选择复制规则或新建，修改名称和 ID。选择现有模块可复用同一份定义。选择复刻模块可保留原类型并使用独立的 ID。直接修改共享模块会影响仍在引用它的自定义规则。默认的局部覆盖只影响所在规则。导出规则为包含所有模块定义的展开快照，导出单个模块为按 ID 索引的对象。

命令行可以直接创建或复刻。

```bash
python scripts/rules.py list
python scripts/rules.py clone study physics --name "物理课堂"
python scripts/rules.py create events --name "活动记录" --modules text date supplement
python scripts/rules.py show events
```

如需添加自己的语义模块，先将以下内容分别保存为 `meeting.json` 和 `extra.json`。ID 为小写字母开头，可含小写字母、数字、下划线和短横，最多 32 个字符。text 必须保留。

```json
{
  "version": 3, "id": "meeting", "name": "会议记录", "color": "default",
  "modules": ["text", "date", "risk"],
  "overrides": {"date":{"cue":"会议日期，保留原格式。"}}
}
```

```json
{
  "risk": {
    "id":"risk", "name":"风险", "type":"content",
    "cue":"仅在原稿明确标出风险时使用。",
    "label":{"mode":"default","value":"风险"},
    "layout":"template", "template":"**{{label}}**\n\n{{body}}",
    "examples":[{"risk":"交期可能延后。"}]
  }
}
```

```bash
python scripts/rules.py save meeting.json --modules extra.json
python scripts/build_rules.py --rule meeting
python scripts/build_rules.py --all
python scripts/build_rules.py --check
python scripts/flow.py start --input "会议.pdf" --work "会议笔记" --rule meeting
```

- 自定义库默认在 `~/.writing-to-md`。也可为上述命令、工作室和 start 指定相同的 `--library`，或统一设置 `WTM_RULE_HOME`。保持用户库与技能安装目录分开。
- 用户库与内置库均按 `modules/ID.json`、`rules/ID/rule.json` 组织。模块引用按列表顺序排列，overrides 允许覆盖识别提示、名称、标签、模板与示例。不能用覆盖修改 ID 和结构类型。
- 新的语义模块采用 content。复刻一种基础模块时沿用其 type。标签模式有 source、default、hidden、fixed。排版有 plain、bold、heading、quote、alert、template。模板须有一个 `{{body}}`，可有一个 `{{label}}`，不能添加图片、链接或 HTML。标题排版作用于标签，正文章节用 heading 模块。
- color 的 default 分别对文字和公式着色，markers 保留双层标记，none 输出无色正文。复杂表格与静态流程图的兼容性取决于阅读器。
- 保存已有用户 ID 会更新定义。工作室和 save 均会校验示例、更新文档。书写原始文件后也可用 build_rules 重新生成。`--check` 只检查，不写文件。变更共享模块后使用 `--all` 覆盖所有引用规则。
- 项目快照 `rule/rule.json` 已合并各模块与局部设置。创建新项目之后的用户库变化不会回写既有项目。

## 输出目录

| 文件或目录 | 内容 |
| --- | --- |
| `incoming/page-NNN.json` | Agent 提交的数组 |
| `transcripts/page-NNN.doc.json` | 当前规范页，含协议版本、页码、可选置信度的值和 blocks |
| `history/` | 版本、退回输入、目视复核登记 |
| `draft/` | 从当前页重新渲染的 Markdown 和裁图 |
| `checks/` | 结构报告、疑点及按需产生的对照材料 |
| `final/` | README.md、note.md、review.md、manifest.json 和 figures/ |
| `metrics/` | 本地命令耗时及汇总 |

成稿按 `<!-- page:N -->` 定位页码。分发时保留相对图片路径。review.md 逐项显示疑点，manifest.json 按 page、path、text 记录疑点，并区分应复核、已登记和未登记的页码。普通问号不会被当成审核条目。
