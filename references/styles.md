# 规则与定制

按场景查找模块和对照示例，请看[内置模块与规则手册](handbook.md)。

新项目的模型输入见 [JSON 页](json.md)。工作室可导入一页 JSON，切换规则预览并下载 Markdown。模块设置中的示例用于试排模板，仍使用旧版源稿标记。命令行可用 `python scripts/rules.py preview --style team.json --file page.json`。

一份规则指定整份笔记的排版，包含六个基础设置、启用的语义模块、模块定义及模板。内置起点有学术、办公、日记、杂记、记事本、简洁、彩笔。例题和会议可以同时出现。配置改变呈现方式，识别时仍以纸面证据为准。

## 工作室

从技能目录运行 `python scripts/studio.py --open`。选择预设后，按需启用模块，修改排版、上级、识别提示与示例，检查阅读效果和生成的 Markdown。草稿与另存的规则保存在当前浏览器的本地存储，受端口、浏览器配置和清理记录影响。试排敏感内容时注意本地留存，跨设备使用请导出 JSON。示例只用于试排，不会添加到真实笔记。

已有项目用 `python scripts/studio.py --work "<项目>" --open`。应用会更新项目根目录的 `style.json`，已有 `final/` 保持原样。执行 `python scripts/flow.py status --work "<项目>"`，确认完成再 `python scripts/flow.py finish --work "<项目>" --force`。切换规则前保留源稿使用过的自定义模块定义。停用会保留原标签和正文，删除定义后旧标记无法解析。

## 让 Agent 定制

在技能目录执行。先查询，再在项目外试排。

```sh
python scripts/rules.py list
python scripts/rules.py guide --preset 办公
python scripts/rules.py guide --preset 办公 --module meeting
python scripts/rules.py save --preset 办公 --name 周会 --enable excerpt --set decision=quote --set level=3 --out weekly.json
python scripts/rules.py preview --style weekly.json --module meeting
```

要新增风险提示，并为决议设定个人识别习惯，把以下内容保存为 UTF-8 的 `patch.json`。

```json
{
  "modules": {
    "risk": {
      "title": "风险",
      "group": "办公",
      "parent": "note",
      "cue": "只在纸上明确写出风险时使用",
      "example": "<!-- wtm:risk 风险 -->\n交期可能延后。\n<!-- /wtm:risk -->"
    }
  },
  "overrides": { "decision": { "cue": "以议定或通过为标志" } },
  "templates": { "risk": "**{{label}}**\n\n{{body}}" }
}
```

```sh
python scripts/rules.py save --style weekly.json --patch patch.json --enable risk --set risk=template --out team.json
python scripts/rules.py check --style team.json
python scripts/rules.py preview --style team.json --module risk
python scripts/rules.py preview --style team.json --file page.md
python scripts/flow.py start --input scans --style team.json
```

`--style`、`--preset`、`--work` 三选一，缺省使用学术。已有项目可以用 `save --work "<项目>" --set risk=inherit --out "<项目>/style.json" --force` 恢复继承，前提是该项目已定义 risk。`--patch -` 和 `preview --file -` 可从标准输入读取。`--enable`、`--disable`、`--remove` 和 `--set` 可重复。默认拒绝覆盖已有文件。

## 规则字段

- `version` 为 2。`name` 是显示名。旧版字符串模块如 `{"modules":{"tip":"提示"}}` 可读，保存后转为对象。若旧自定义 ID 已被新内置模块占用，先同步重命名规则和源稿中的 ID。
- `enabled` 列出启用的模块。开启子项自动开启上级，停用上级连同子项停用。`parent` 表示依赖关系，`inherit` 才继承上级的排版。正文的嵌套顺序独立于继承关系。循环依赖会报错。
- `modules` 定义新模块。ID 以小写英文字母开头，后接小写字母、数字、下划线或连字符，总长最多 32。`title` 必填，`parent` 默认 `annotation`，空字符串表示独立模块。`overrides` 用相同字段修改内置模块。`cue` 供识别时阅读，`example` 使用[源稿标记](modules.md)。`title` 不会自动插入正文。
- `labels` 按模块配置标签。`source` 跟随原稿，`default` 补默认值，`fixed` 统一替换，`hidden` 隐藏。见[策略和示例](handbook.md#标签与普通笔色)。
- `options` 里的语义模块可选 `plain`、`bold`、`heading`、`quote`、`alert`、`template`，有上级时可选 `inherit`。`templates` 使用 Markdown，各含一次 `{{label}}` 与 `{{body}}`，不接受 HTML。标签可能为空，正文可能多段，优先把正文单独留一段。不要在模板添加原文没有的结论、编号或任务状态。
- 补丁对模块和内置改写按属性合并，其他映射逐键替换。删除单个改写可用 `{"overrides":{"decision":null}}`。`enabled` 数组整组替换。`--remove risk` 仅删除自定义项，先处理依赖它的子项和旧示例。

| 必备设置 | 值与作用 |
|---|---|
| `font` | 12–24，浏览器预览字号。Markdown 不强制字体大小 |
| `headingLevel` | 2–4，JSON 章节标题省略 level 时使用，默认 2 |
| `level` | 2–4，标题式模块的井号个数 |
| `reader` | `basic` 通用、`math` 支持数学、`enhanced` 支持扩展语法 |
| `color` | `block` 默认着色、`markers` 仅保留颜色标记、`full` 公式单独着色、`none` 不保留颜色标记 |
| `table` | `auto` 自动、`pipe` 管道、`mermaid` 流程图、`grid` 横竖线式、`html` 合并表、`image` 保留原图、`array` 数学数组、`linear` 展开 |

`check` 校验规则结构并试排全部示例。它无法验证阅读器能力或判定手稿是否读对。自定义模板尤其需要下载样稿，在目标阅读器复查公式、段间距和空标签。
