# 逐页源稿标记

此页用于旧项目、`flow.py start --format md` 以及规则模板示例。默认转录请使用 [JSON 页](json.md)。

普通段落直接写 Markdown。只在原稿已有结构时标注模块。运行 `python scripts/rules.py guide --work "<项目>"` 查看当前可用 ID 和识别提示，附加 `--module question` 只读一个示例。需要改变样式时查[规则与定制](styles.md)。

## 题解与嵌套

```markdown
<!-- wtm:question 例 2 -->
求 $x^2=9$ 的实数解。

<!-- wtm:solution 解 -->
$x=\pm3$
<!-- /wtm:solution -->

<!-- wtm:note 注意 -->
不要漏掉负根。
<!-- /wtm:note -->
<!-- /wtm:question -->
```

起止标记单独成行，成对、同页、由内向外闭合。ID 后只填原稿标签。原稿无标签时写 `<!-- wtm:note -->`，禁止凭空补「注意」。段落间留空行，保留空题、未完成的推导和列表勾选状态。无把握时保留普通文字。代码块不解析标记。

| 纸面内容 | 常用模块和边界 |
|---|---|
| 学习笔记 | `question`、`solution`、`definition`、`theorem`、`proof`、`pitfall`。只有写了证明才标证明 |
| 办公 | `meeting` 可包含 `agenda`、`speaker`、`decision`、`action`。讨论意见不能改写成决议 |
| 日记 | `date`、`mood`、`journal`、`reflection`。日期保留原写法，不推断心情 |
| 杂记 | `excerpt`、`idea`、`aside`、`source`。区分摘录和作者批注 |
| 记事本 | `memo`、`checklist`、`reminder`。已完成写 `- [x]`，空框写 `- [ ]` |
| 共用 | `annotation`、`note`、`supplement`、`summary`、`figure`。只转录已有总结，图像用[真实裁图](operations.md#裁图和复核) |

## 颜色与数学

```markdown
<!-- ink:blue -->条件 $x>0$ 必须保留。<!-- /ink -->

$(a+b)^2=a^2+\wtmInk{red}{2ab}+b^2$
```

支持 red、blue、green、orange、purple、gray。行内颜色范围可以包含完整行内公式，不能跨行、互相嵌套或包代码。公式内部用 `\wtmInk`，如 `$\wtmInk{blue}{\frac{x^2}{a_i}}$`。支持单行、最多八层花括号，不允许嵌套颜色。复杂局部颜色无法表达时保留普通公式，必要时用原图核对，避免用 HTML 包公式。

学术预设让同一笔色范围内的文字、标点和行内公式继承同一个颜色。增强阅读器加全色时公式走 `\textcolor`，通用模式去色。引用含块公式、表格或嵌套提示时回退为粗体标签。项目可查 `checks/style.json` 里的警告。

## 表格

每行一条记录，第一行是纸面表头。相邻单元格用空格、竖线、空格分隔，无外框和分隔行。下例首行以两个空格开头，保留空白左上角。

```markdown
<!-- wtm:table -->
  | 甲 | 乙
数量 | $2$ | $3$
金额 | $4$ | $6$
<!-- /wtm:table -->
```

```markdown
<!-- wtm:table -->
$x$ | $f(x)$
$1$ | $2$
$2$ | $4$
<!-- /wtm:table -->
```

```markdown
<!-- wtm:table -->
组别 | 条件 | 结果
甲 | $x>0$ | $$\frac{1}{x}$$
^ | $x=0$ | 无定义
<!-- /wtm:table -->
```

- 第一例通常生成管道表，第二例为数学数组，第三例按行展开。`^` 复制上一数据行同列内容，`<` 复制左格，仅用于确有合并的格子。表格内不嵌套模块。
- 单元格内数学竖线优先写 `\mid`、`\lvert`、`\rvert`。单元格中的块公式在源稿中占一行。通用模式把含数学的表展开，复杂混合表优先选 `linear`。
- 没有表头时不要杜撰或把首条数据当标题。可逐行保留原始内容。无法用单层表头表达的复杂结构请保留裁图，逐项转录可见文字与公式。纯文本合并表格另见[交付格式](output-spec.md#表格)。
