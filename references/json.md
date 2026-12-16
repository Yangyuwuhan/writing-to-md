# JSON 页

新项目的识别结果按页保存为 JSON。生成时只传数组。脚本补充版本、页码和置信度，保存在 `transcripts/page-NNN.doc.json`。正文每次从该文件重排。输出给读者的仍是 [Markdown 笔记包](output-spec.md)。

## 只取当前需要的结构

```sh
python scripts/rules.py schema --work "<项目>"
python scripts/rules.py schema --work "<项目>" --module solution --module math
python scripts/rules.py schema --preset 办公 --module meeting --module action --full
python scripts/rules.py preview --style team.json --file page.json
```

`start` 已返回当前可选键和用户改写的识别提示。没有必要重复获取。指定模块只返回该项的提示和最小示例。添加 `--full` 才构造 JSON Schema，适合支持结构化输出的宿主，可重复指定模块缩小范围。Schema 约束结构，运行时还会检查列数、坐标、转义和嵌套。无需额外依赖。预览也能读取脚本保存的完整页文件。命令行标准输入用 `preview --json --file -`。

## 页的最小形式

```json
["下午有雨。",{"note":"周五归还书籍。","label":"注意"}]
```

数组顺序就是阅读顺序。每一项用一个内容键表示模块，通用可选属性为原文标签 `label`、笔色 `ink`、被划掉的原文 `old` 和核对说明 `doubt`。单色段落可直接写字符串。无内容的空白页提交 `[]`，不要用空白页代替无法辨认的页。`--confidence` 可选，范围 0–1。

```json
[
  {"heading":"导数与微分","level":2},
  {"question":"求 $f(x)=x^2$ 的导数。","label":"例 3"},
  {"solution":["由导数定义，",{"math":"f'(x)=\\lim_{h\\to0}\\frac{(x+h)^2-x^2}{h}=2x"}],"label":"解","ink":"red"},
  {"note":"约去因子前，须有 $h\\ne0$。","label":"注意","old":"h=0"}
]
```

题解等语义模块的值用文字或子块数组。父块颜色传给子块，子块可另选颜色。自定义模块与内置模块使用同一种格式，例如 `{"risk":"延期","label":"风险"}`。旧自定义 ID 与基础键或属性同名时，使用命令返回的 `@` 前缀键。换规则时已定义但停用的模块保留正文并提示。自定义 ID 必须在目标规则中有定义。

## 只在必要时拆分颜色

```json
[
  {"text":["条件 ",{"text":"必须","ink":"red"}," 保留。"]},
  {"math":["(a+b)^2=a^2+",{"text":"2ab","ink":"blue"},"+b^2"]}
]
```

`text`、`heading`、表格单元格和 `math` 可使用连续片段。局部色不要切断 LaTeX 命令或公式定界符。完整公式写在 `math` 中，使用双反斜线表达 JSON 内的一个反斜线。例如 `"\\theta"`。未转义的 `\t` 会形成制表符。错误提示中的数组位置从 0 开始。校验不能替代原图核对。

## 表格、跨列说明和图

```json
[
  {"table":[["","甲","乙"],["数量","$2$","$3$"],["备注",{"text":"待确认","ink":"red"},""]]},
  {"annotation":"甲乙两组共用同一说明。","label":"联系"},
  {"image":[120,210,670,550],"label":"图 1","doubt":"核对右侧箭头"}
]
```

第一行为表头。普通格用字符串。局部彩字保留在原格，如 `["样本",{"text":"（需复核）","ink":"red"}]`。保留空白首格，严格等宽。表内的竖线、`<`、`^` 按原文保留。跨列说明按原顺序在表后录一次。没有表头或复杂跨行布局时保留原图并逐条转录，勿虚构表头。当前格式没有任意合并单元格属性。

图片按千分比裁切，原色不变。脚本给文件名加页号和裁切框摘要。坐标修正后旧裁图仍在工作目录，交付只复制正文引用的图片。工作室读取页 JSON 时仅预览图片占位符，不会读取项目原图。

## 兼容和重排

- 旧项目和单独运行 `ingest.py` 的项目默认为旧版 Markdown。需要新建这种项目可用 `flow.py start --format md`，随后使用[旧源稿语法](modules.md)。旧的 `page-NNN.json` 仍是可选置信度文件。
- 新项目使用 `flow.py start` 默认的 JSON 模式，项目内不混用两种逐页文件。`page` 只接收页数组，修改后用原页号加 `--force` 重新提交。不要用最初的临时输入文件覆盖带元数据的存档页。
- 在工作室应用新规则或用 [rules.py](styles.md) 更新项目的 `style.json`，再运行 `flow.py finish --work "<项目>" --force`。旧成稿保留备份。若使用 `cleanup.py`，需要将来重排时应保留源稿、页图及项目配置。
