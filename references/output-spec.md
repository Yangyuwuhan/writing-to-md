# 页稿、规则与交付文件

## 先选对文档

每套规则默认按模块定义生成三份资料。用户规则可单独编辑 Agent 文档。内置规则和内置模块只读，可复刻后修改。

| 读者 | 用途 | 学习 | 日常 |
| --- | --- | --- | --- |
| 转录 Agent | 模块选择、字段与简例 | [RULE.md](../rules/study/RULE.md) | [RULE.md](../rules/daily/RULE.md) |
| 用户 | 每个模块的完整示例和排版说明 | [GUIDE.md](../rules/study/GUIDE.md) | [GUIDE.md](../rules/daily/GUIDE.md) |
| 支持结构化输出的宿主 | 可选的 JSON Schema 2020-12 | [schema.json](../rules/study/schema.json) | [schema.json](../rules/daily/schema.json) |

转录时读项目里的 `work/rule/RULE.md`。`start` 同时将模块和局部设置保存为 `work/rule/rule.json`，程序按该快照校验并渲染。后续修改用户库不会改变旧项目。`GUIDE.md` 和 `schema.json` 留在规则库中。Schema 只覆盖结构，公式边界、坐标顺序、表格源码和排版仍由程序检查。

## Agent 提交的页稿

`start` 和 `context` 默认在顶层返回 `page_list`，`plan` 在各任务内返回 `page_list`。使用 `start --compact` 或 `plan --compact` 时，按[分工计划](operations.md#连续分页与边界复核)用 `context --pages` 取回负责页的条目。

逐页按 `images` 顺序看图。任务起点或原稿跳页后先看紧邻的上页（如有），再看当前页。连续转录时复用上页，只新开当前图。上文不可用或衔接不明时，通过 `previous_image` 补看。只把当前页写到 `output_file`，即 `work/incoming/page-NNN.json`。`NNN` 是从 1 开始的项目页号，至少三位。一页一个 UTF-8 JSON 数组，以下是「学习」规则的示例。

```json
[
  {"heading":"整除与因数"},
  "当 $b\\mid a$ 时，称 $b$ 是 $a$ 的一个【【red:因数】】。",
  {"question":"写出 6 的正因数。","label":"例 1"},
  {"solution":["$1,2,3,6$。",{"supplement":"不要漏掉 1。"}],"ink":"blue"},
  {"text":"共 4 个。","doubt":"原稿先写 3，后改为 4。"}
]
```

- 普通正文可直接写字符串。对象只放一个启用的模块键，可附 `label`、`ink`、`doubt`。只有标题类型可加 `level`，取 2、3、4，默认 2。`text` 的值必须是字符串，语义模块可用字符串或非空子块数组。
- `label` 保留原标签。原文和默认标签相同就省略。原文无标签而规则会补标签时，用 `"label":""` 抑制显示。题号写进标签后，正文不重复一遍。
- `ink` 为整块笔色。省略时继承上级，最外层默认普通笔色。局部用 `【【red:词语】】`，`default` 恢复普通色。局部标记不能互相嵌套，可以包住整个公式或只标公式内部的一段，避免交叉闭合。
- `doubt` 是一个非空字符串，写明位置、原读法和不确定的部分。每个含 `doubt` 的块计一项，同一块多处疑点一起说明。正文只保留可辨内容或修改后的结果，说明进入 `work/review.md`。普通问号和加粗问号照录，不触发统计。
- 确认空白的页写 `[]`。整行都无法辨读时，用 `{"text":"","doubt":"第二行笔迹模糊"}` 保留位置。整页图片无法打开或无法辨读时报告页码，先解决输入问题。

### 续写和疑点定位

对照上页末尾和当前页开头。确认延续上页时，仅在顶层数组的第一个正文或语义块加 `"continuation":true`。该块不补默认标签，原稿写了「续」等标签时用 `label` 照录。即使项目只选中一页，只要该页在原稿中有前页，就可以标记续写。原稿首页不能标记续写。

```json
[
  {"solution":"因此可得 $q=2$。","continuation":true},
  {"text":"验算见下页。","doubt":"最后两个字较淡。","doubt_box":[410,740,590,800]}
]
```

`doubt_box` 只能随 `doubt` 使用。按当前整页的比例给出 `[左,上,右,下]`，取 0–1000 的整数，左小于右，上小于下。复核时可查看放大的原稿区域。疑点框不计入正文插图。

### 箭头旁批与脚注

规则启用 `annotation` 后，把有箭头的旁批紧接在所指文字或公式块之后，放在同一数组内。`annotation` 写批注原话，`target` 用一行照录所指的原词或数学子式，去掉笔色和加粗标记。有明确标签才写 `label`。连续多条旁批可以指向同一块中的不同位置。

```json
[
  "在**闭区间**内取 $x=2$。",
  {"annotation":"别漏条件","target":"闭区间"},
  {"annotation":"代入这一点","target":"$x=2$"},
  {"solution":[
    "$$\\frac{4h+h^2}{h}$$",
    {"annotation":"别把这一项丢了！","target":"$h^2$"}
  ]}
]
```

第 1 页的 Markdown 输出如下。标号自动生成，定义放在同页正文之后。脚注中重述数学子式，避免在推导中插入 Markdown 标记。

```markdown
在**闭区间**[^p1-a1]内取 $x=2$[^p1-a2]。

**解**

$$\frac{4h+h^2}{h}$$

[^p1-a3]

[^p1-a1]: 别漏条件

[^p1-a2]: $x=2$　代入这一点

[^p1-a3]: $h^2$　别把这一项丢了！
```

- 文字标号紧跟原词。行内公式标号紧跟闭合的 `$`，独立公式的标号放在闭合的 `$$` 后另起一段。两类公式的 `target` 都只用一对 `$`，可指向其中一项。
- 目标必须在前一个文字或公式块中唯一出现。找不到或有多处匹配时，保留普通旁批并给出页级警告。可将目标写得更完整，或按原稿拆开长段后重交。不能确定指向时省略 `target`，用 `doubt` 记录疑点。
- 无箭头的提示沿用原有排版。图内箭头保留在裁图中，数学推导和流程连线按相应语法转录。文字强调统一用 `**原文**`，保持公式内部的 LaTeX 不变。

### 图表怎么选

下表适用于启用了相应模块的规则。「日常」内置规则只有 `text`、`date`、`supplement`，需要图表时可以复刻后添加模块。

| 原稿 | 在 `table` 中提交的内容 |
| --- | --- |
| 普通行列表 | 完整 Markdown 管道表字符串。表头和分隔行齐全，分隔行每列至少三个短横，空格、原有短横和零分别保留 |
| 分布律等数学表 | 单个 LaTeX `array` 环境，至少两行，列格式限 `c`、`l`、`r` 和竖线，各行列数一致 |
| 合并单元格 | 完整 HTML 表。使用 `table`、`tr`、`th`、`td`、`br`，可使用 `thead`、`tbody` 分组，单元格可用 `rowspan`、`colspan` |
| 流程图 | 静态 Mermaid `flowchart` 或 `graph` 源码，保留节点和连线，不含交互、链接、HTML 或样式指令 |
| 关系难辨、结构过于复杂或目标阅读器无法显示 | 裁框数组，图注另行转录 |

管道表里的绝对值可以直接写成 `$|x|$`，导出时会变成 `$\vert x\vert$`，避免阅读器把公式拆成多列。普通文本中的竖线写成 `\|`（在 JSON 字符串中写 `\\|`）。带竖线的 `array` 请单独提交为数学表格。

插图用 `image`，表格裁切用 `table`。裁框顺序为 `[左,上,右,下]`，原点在左上角。横坐标除以整页宽度、纵坐标除以整页高度，各乘 1000 取整数。左小于右，上小于下，数值范围 0–1000。

```json
[
  {"table":"| 项目 | 数值 |\n| --- | --- |\n| 甲 |  |\n| 乙 | - |\n| 丙 | 0 |"},
  {"table":[80,340,910,570]},
  {"image":[120,630,800,920]}
]
```

## 创建和复用规则

### 工作台

模块定义一类内容的识别条件、标签和版式。规则把多个模块组合起来，决定转录时可以使用哪些模块。可以直接告诉 Agent 想要的效果，例如「基于日常规则新建会议记录规则，新增风险模块。仅在原稿明确标出风险时使用，标签加粗，正文另起一段。先试排一条示例，等我确认后保存。」保存后，可让 Agent 用「会议记录」规则转录新笔记。

运行 `python scripts/studio.py --open`，或在 Windows 上双击 Skill 目录中的 `Studio.cmd`。工作台默认入口为 [http://127.0.0.1:18642/](http://127.0.0.1:18642/)。无项目时直接显示「规则与模块」。已打开[项目工作台](operations.md#项目工作台)时，从顶部进入「规则与模块」即可。

1. 选择「复刻规则」或「新建规则」，填写新 ID。
2. 添加已有模块或新建内容模块，填写识别提示，调整标签和版式。引用模块会共享定义，局部覆盖只影响当前规则。希望独立修改时用「复刻模块」。
3. 右侧默认展示「当前模块」的 Markdown 源码。「全套示例」按模块顺序拼接示例，「Agent 文档」展示当前规则的转录说明。可用默认阅读器查看 Markdown 的排版效果。
4. 点击「保存规则」。保存共享模块会更新引用它的其他用户规则。

- 在内置「学习」规则中选择「插图」或「全套示例」，用默认阅读器打开即可看到折纸示意图。下载带图的 Markdown 示例会得到 ZIP，解压后将 `preview.md` 与 `figures/` 放在一起。手填 JSON 和用户规则的试排不附这张图，实际笔记按原稿裁图。
- 在右侧「JSON」中可直接粘贴或编辑**页数组**，切回 Markdown 查看试排结果。试排稿不会随规则保存，要留稿请在 JSON 页下载。中栏的「模块示例」属于规则定义，保存时会写入规则库。
- 「导出规则」得到展开的规则快照，包含完整模块对象。命令行 `rules.py save` 接受下方的**规则源定义**，两种格式不能直接互换。备份可继续编辑的规则时保留用户库的 `rules/` 和 `modules/`。

### 编辑 Agent 文档

选中用户规则，在「Agent 文档」中直接编辑完整的 Markdown，再点「保存规则」。内置规则需先复刻。新项目会使用这份文档，已有项目仍沿用原快照。

重新构建规则会保留手写文档，修改模块后请同步检查文档。想重新跟随模块更新，点击「恢复自动生成」并保存规则。编辑文档只改变 Agent 读到的说明，模块结构和排版仍由规则配置决定。

### 删除与恢复规则

选择已保存的用户规则，点击「删除规则」并确认。规则目录会移到用户库的 `trash/` 下，共享模块和已有项目保持不变。尚未保存的新规则可用「放弃草稿」。内置规则不能删除。

命令行删除示例为 `python scripts/rules.py delete events --yes`。如需恢复，在返回的 `backup` 目录中找到 `rule.json`，运行 `python scripts/rules.py save "备份目录/rule.json"`。请先核对规则 ID，`save` 会覆盖同 ID 的用户规则。

### 命令行

用户库默认放在 `~/.writing-to-md`，可用 `WTM_RULE_HOME` 或 `--library` 指向 Skill 目录外的独立位置。命令行、工作台、构建脚本和 `flow.py start` 要使用同一个库。`--library` 优先于环境变量。

```bash
python scripts/rules.py list
python scripts/rules.py clone study physics --name "物理课堂"
python scripts/rules.py create events --name "活动记录" --modules text date supplement
python scripts/rules.py show events
```

`clone` 和 `create` 需要新 ID。规则和模块 ID 以小写字母开头，其余可用小写字母、数字、下划线和连字符，最多 32 个字符。避开 `label`、`ink`、`doubt` 等保留名。每套规则必须含 `text`。

### 示例 · 在会议记录中增加「风险」

将规则源定义保存为 `meeting.json`。`version` 填规则格式编号 `3`。`modules` 按顺序列出模块 ID，`overrides` 只覆盖已启用模块的属性，不能替换 ID 和结构类型。

```json
{
  "version": 3,
  "id": "meeting",
  "name": "会议记录",
  "color": "default",
  "modules": ["text", "date", "risk"],
  "overrides": {"date": {"cue": "会议日期，保留原格式。"}}
}
```

将新增模块保存为 `extra.json`。最外层用模块 ID 索引，`examples` 里放可以实际渲染的示例块。

```json
{
  "risk": {
    "id": "risk",
    "name": "风险",
    "type": "content",
    "cue": "仅在原稿明确标出风险时使用。",
    "label": {"mode": "default", "value": "风险"},
    "layout": "template",
    "template": "**{{label}}**\n\n{{body}}",
    "examples": [{"risk": "交期可能延后。"}]
  }
}
```

以下命令假设两个 JSON 文件在当前目录。`save` 会覆盖用户库里同 ID 的定义，并自动更新相关文档。首次试用可给所有命令指定同一独立测试库。

```bash
python scripts/rules.py save meeting.json --modules extra.json
python scripts/build_rules.py --rule meeting --check
python scripts/flow.py start --input "../会议.pdf" --work "../会议笔记" --rule meeting
```

### 配置与构建

| 配置 | 行为 |
| --- | --- |
| `agent_document` | 用户规则源定义中的可选字段，保存整份 Agent 文档的 Markdown 正文。构建时用它写入 `RULE.md`，省略时按模块自动生成 |
| `color` | `default` 分别为文字与公式着色，`markers` 保留双层标记，`none` 输出无色正文。原始 JSON 仍保留笔色 |
| `label.mode` | `source` 沿用原稿，`default` 在省略标签时使用默认值，`hidden` 隐藏，`fixed` 固定显示指定值。显式空标签优先隐藏 |
| `layout` | `plain`、`bold`、`heading`、`quote`、`alert`、`template`。`heading` 布局影响标签，章节标题使用标题模块 |
| `template` | 必须有且仅有一个 `{{body}}`，最多一个 `{{label}}`。不支持 HTML、链接、图片。模板需要标签但当前块无标签时直接输出正文 |

手改用户库的 `rules/ID/rule.json` 后运行 `python scripts/build_rules.py --rule meeting`。修改共享的 `modules/ID.json` 后运行 `python scripts/build_rules.py --all`。加 `--check` 只检查生成文件是否缺失或过期。构建时会校验引用和示例。

## 文件保存在哪里

`--work` 指向项目根目录。笔记文件夹与 `work/` 并列。以 `finish --title "高数课堂笔记"` 为例，默认交付的文件夹只含以下内容。

```text
高数课堂笔记/
├── 高数课堂笔记.md
└── figures/
    ├── p002-01.png
    └── p002-02.png
```

笔记名不会作为新标题插入正文。图片以项目页号和本页不同裁框首次出现的顺序编号，页号至少三位，序号至少两位。上例是第 2 页的两张裁图。同页相同裁框复用一个文件。无图时也保留空的 `figures/`。

仅当 `finish` 带 `--keep-json` 时，笔记文件夹才包含 `json/page-001.json` 等文件。每页保存一个与交付版 `blocks` 对应的 UTF-8 数组，沿用[输入格式](#agent-提交的页稿)。新项目保留最后一次提交的原始页数组，校对或改框后以修订稿为准。导出不含规范页外壳、内部管理字段和修订历史。可用 [`batch --dir` 再次提交](operations.md#保留逐页-json)。

### 项目资料

| 相对项目根目录的路径 | 内容与生成时机 |
| --- | --- |
| `work/project.json`、`work/rule/` | 项目选项、页图索引、分工边界和规则快照。`plan` 只保存边界，任务列表随命令返回 |
| `work/input/` | 含选中页的原文件副本。`start --reference` 跳过复制 |
| `work/pages/` | 选中页的 PNG。选区外的上一页原图存入 `work/pages/context/`，两种导入方式均保留页图 |
| `work/incoming/page-NNN.json` | 待提交或退回的页数组。默认接收成功后移除未再改动的临时稿。`batch --dir` 保留外部文件 |
| `work/transcripts/page-NNN.doc.json` | 每页一份当前规范页，包含 `blocks`、版本及校验信息 |
| `work/history/page-NNN/` | 修订时归档旧稿 `vNNNN.json`，目视登记时写入 `checked.json`。仅 `--debug` 项目保留 `raw/` 原始提交和 `rejected/` 校验退回记录 |
| `work/.cache/draft/`、`work/.cache/checks/` | 按需生成的选页 Markdown、裁图、对照页及检查材料。常规 `finish` 不留整稿缓存 |
| `work/metrics/` | 仅 `start --debug` 启用命令事件和统计汇总 |
| `work/review.md` | 最近一次交付的说明和审核报告，含指向正文的相对链接、检查结果与疑点 |
| `work/manifest.json` | 最近一次交付的文件清单、来源与复核记录 |
| `work/backups/final-时间戳/` | `finish --force` 替换成稿时保留的旧版 |

**修订页稿**　规范页的 `version` 表示格式版本，`revision` 表示该页的修订号。`page` 为项目页号，未提供的 `confidence` 为 `null`。改框、恢复或交互校对后，取最新规范页的 `blocks` 数组作为下一次提交的起点。勿直接修改规范页或提交整个对象。

**核对成稿**　正文锚点 `<!-- page:N -->` 使用项目页号。`work/manifest.json` 中的 `output_name` 和 `source_note` 分别给出文件夹名和正文文件名。`fragments` 记录原文件名、文件内页号 `source_page`、原稿连续页号 `source_index` 和续写标记。`questions` 记录页码、块路径、类型、说明及可选的 `box`。`boundaries` 列出分工交接的项目页对，`visual_review` 记录应复核、已登记、未登记及仍需复核的页。

仅选部分页时，项目里仍可能有整份 PDF 和选页范围外的上一页原图。对外分享前检查笔记名、正文、裁图和可选的 `json/`。页数组可能保留未写入正文的疑点和涂改记录。需要继续改稿时保留完整项目。
