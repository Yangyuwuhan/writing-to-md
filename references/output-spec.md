# 参考输出规范

本规范定义 `writing-to-md` 的交付标准，用于生成前统一口径、生成后逐项验收。规范用语：**必须**、**不得**、**应当**、**可以**。

## 1. 范围

- 输入：平整扫描的手写笔记图片，或多页 PDF。
- 输出：`final/` 下的 `note.md`、`manifest.json`、`figures/`、`review.md`。
- 不包含：PDF 转换、排版美化、图像重绘、印刷体批量 OCR、内容改写、解题或翻译。
- 适用/不适用/需预处理的完整说明见 `boundaries.md`。

## 2. 项目与交付结构

```text
<project>/
  project.json
  input/
  pages/
    pages.json
    page-001.png
  transcripts/
    page-001.md
    page-001.json
  draft/
    note.md
    manifest.json
    figures/
      page-003-figure-1.png
  checks/
    questions.md
    mdcheck.json
    zoom-page-003.png
  final/
    note.md
    manifest.json
    figures/
      page-003-figure-1.png
    review.md
```

命名规则：

| 对象 | 规则 | 示例 |
|---|---|---|
| 页图 | `page-` + 三位页号 | `page-001.png` |
| 识别片段 | `page-` + 三位页号 | `page-001.md` |
| 裁剪图 | `page-` + 页码 + `-figure-` + 序号 | `page-003-figure-1.png` |
| 局部复核图 | `zoom-page-` + 页码 | `zoom-page-003.png` |

`draft/figures/` 是正文图片源；`final/figures/` 是交付副本。`final/figures/` 必须存在，没有图片时为空目录。

## 3. `note.md`

### 3.1 文件级

- 编码 UTF-8，换行 LF，无 BOM。
- 不得以 YAML frontmatter、HTML 头或 `<style>` 开头。
- 每一页都必须以页锚点开始，格式固定：`<!-- page:N -->`，N 从 1 开始、连续、不重复。
- 页与页之间恰好一个空行；行尾不留空格；文件以一个换行结束。
- 标题只写入 `manifest.json`，`note.md` 不自动注入总标题；原文有标题时按原文写 `##`。

### 3.2 结构

- 标题从 `##` 开始，建议最多到 `####`，不要跳级；`#` 只用于整份文档的总标题（可选）。
- 段落之间一个空行，不用空格或制表符缩进段落。
- 只有原文确实是列表时才用 `-` / `1.`；行首题号必须转义为 `13\.`。
- 多栏按阅读顺序转录；分栏顺序不确定时加 `<!-- 存疑: 分栏顺序不确定 -->`。
- 原文是什么语言就写什么语言；不翻译、不改写；中英混排保持原样。
- 正文印刷体正常转录；页眉、页脚、页码、格线、水印不转录；无法判断归属的印刷体保留原文并加 `<!-- 存疑: 印刷体归属不确定 -->`。
- 引用块用 `>`；提示类注解用 GitHub Alerts：

| 原文含义 | 写法 |
|---|---|
| 提示、技巧、方法 | `> [!TIP]` |
| 注意、备注、补充 | `> [!NOTE]` |
| 重要、关键 | `> [!IMPORTANT]` |
| 警告、易错 | `> [!WARNING]` |
| 小心、陷阱 | `> [!CAUTION]` |

`[!TYPE]` 必须大写、单独占引用块第一行。

- 空白页保留页锚点，正文不写内容，不得跳过或编造。

### 3.3 留档注释

| 注释 | 用途 |
|---|---|
| `<!-- page:N -->` | 页锚点，必须 |
| `<!-- 原读法: ... -->` | 被划掉或改写前的原文 |
| `<!-- 存疑: ... -->` | 字形可疑、印刷体归属不确定、分栏顺序不确定等 |

- `原读法` 与 `存疑` 会进入 `checks/questions.md` 和 `final/review.md`；注释本身不渲染。
- 注释另起一段或放在相关段落之后，不得放进 `$$` 公式内部。
- 无法确定归属的旁注独立成段，原样写出，不得并入公式。

### 3.4 数学

- 行内：`$x^2$`；独立公式：`$$ ... $$` 且单独成段。
- 多行推导用 `\begin{aligned} ... \end{aligned}`。
- 不得把整段推导塞进行内 `$...$`；不得用 `\(...\)`、`\[...\]`。
- 公式内的换行用 `\\`，不得写成 Markdown 换行。
- 每个 `$...$`、`$$...$$` 必须成对；行内 `$` 不得跨段。
- `mdcheck` 只给 `math-unpaired` warning，不解析 LaTeX；交付前必须人工核对公式。

### 3.5 颜色

固定六色，只允许以下写法：

| 笔迹 | 色值 |
|---|---|
| 红笔 | `#C00000` |
| 蓝笔 | `#1F6FEB` |
| 绿笔 | `#2E7D32` |
| 橙/黄笔 | `#E65100` |
| 紫笔 | `#6A1B9A` |
| 铅笔/浅灰 | `#6B6B6B` |

```markdown
红笔 <span style="color:#C00000">先看条件</span>。
```

- 只包真正有颜色的文字，不得整段包裹。
- 不得嵌套 `<span>`；不得用 `<font>`、`color:` 以外的样式属性。
- 公式有颜色时整体包住：`<span style="color:#1F6FEB">$x^2$</span>`。

### 3.6 表格

- 只使用管道表：首行表头，第二行分隔行，其后数据行。
- 每一行的单元格数必须与表头一致；分隔行也必须一致；单元格内的竖线写成 `\|`。
- 合并单元格拆成多行或用空单元格，不得使用 grid 表或 HTML 表。
- 跨页表格在下一页继续，可以加“（续）”；不要求还原原始边框。

```markdown
| 项目 | 说明 |
|---|---|
| $a$ | 示例 |
| $b$ | 示例 |
```

### 3.7 图形

- 图形只裁切、不重画：从原页裁到 `draft/figures/page-NNN-figure-K.png`。
- 正文只写相对路径：

```markdown
![图 p3-1](figures/page-003-figure-1.png)
```

- 不得写 TikZ、Mermaid、SVG 代码，不得引用网络图片或绝对路径。
- 图形跨页时在每页分别裁切，或在交付说明中注明不完整；不要拼接重绘。
- 页眉、页码、格线不要裁进 figure。

### 3.8 脚注

允许标准 Markdown 脚注：

```markdown
正文中的说明[^1]。

[^1]: 脚注内容。
```

- 不得使用 HTML 脚注或 `<sup>` 模拟。
- 脚注定义可以放在页面末尾或文末；同一文档内 id 不重复。

### 3.9 代码

- 原文是代码时用 fenced code block，语言可写 `text` 等。
- 代码块里的 `\input`、`\usepackage` 等原样保留，`mdcheck` 不检查代码块内容。
- 行内代码用反引号；不要把整段推导放进代码块。

### 3.10 禁止项

- YAML frontmatter、`:::` 围栏 div、`{.red}` 一类属性语法。
- `<mark>`、`<u>`、HTML 表格、`<style>`、`<font>`；除 `<span style="color:#...">` 外的 HTML。
- grid 表、Mermaid、TikZ。
- 页眉、页脚、页码、格线、装订孔、水印。
- 行首未转义的题号 `13.`。
- 正文中出现 `\input`、`\usepackage`、`\includegraphics`、`\write` 等 TeX 命令（只能出现在行内代码或代码块里）。

## 4. `manifest.json`

最终 `final/manifest.json`：

```json
{
  "title": "课堂笔记",
  "generated_at": "2026-11-24T20:30:00+08:00",
  "source_note": "note.md",
  "pages": 2,
  "fragments": [
    {"page": 1, "confidence": 0.92},
    {"page": 2, "confidence": 0.9}
  ],
  "open_questions": 0,
  "original_inputs": [
    {"file": "scan-01.png", "size": 123456, "sha256": "…", "pages": 1}
  ],
  "released": true,
  "released_at": "2026-11-24T20:31:00+08:00",
  "md_sha256": "9f2c…",
  "deliverable": "markdown"
}
```

| 字段 | 必须 | 说明 |
|---|---|---|
| `title` | 是 | 由 `--title` 指定，缺省为“手写笔记” |
| `pages` | 是 | 等于页锚点数量，也等于 `pages/pages.json` 页数 |
| `fragments[].confidence` | 否 | 0–1；缺失表示未评估 |
| `open_questions` | 是 | 待确认项数量 |
| `original_inputs` | 是 | 原始输入文件名、大小、SHA-256、页数 |
| `released` | 是（交付时） | 只有 mdcheck 通过才为 true |
| `md_sha256` | 是（交付时） | `note.md` 的 SHA-256 |
| `deliverable` | 是（交付时） | 固定 `markdown` |

草稿 `draft/manifest.json` 可以包含 `fragments[].file` 等中间路径；最终 manifest 不再引用会被 cleanup 删除的中间文件。

## 5. `review.md`

```markdown
# 交付说明

- 生成时间：2026-11-24T20:31:00+08:00
- 正文：`note.md`（2 页，30 行）
- 图片：`figures/`（1 个文件）
- 自动检查：通过

## 警告

- `line-number` 第 4 行：行首数字可能被渲染成列表

## 待确认

- **p1** edit：`原文`
- **p2** doubt：`印刷体归属不确定`
```

- “自动检查”必须来自本次运行生成的 `checks/mdcheck.json`；失败时逐条列出错误码。
- “待确认”必须与 `checks/questions.md` 一致；没有时写“（无）”。
- 最终 `review.md` 不得引用 `draft/`、`checks/`、`transcripts/` 等中间路径。
- `--allow-errors` 生成的交付，`released` 为 false，`review.md` 必须写明“未通过自动检查”。

## 6. 完整参考样例

以下内容可作为格式对照。图片需真实存在于 `draft/figures/` 才能通过 `mdcheck`。

````markdown
<!-- page:1 -->

## 课堂笔记

### 一、基本概念

正文与 $a^2+b^2=c^2$。

$$
\frac{1}{2}
$$

红色重点 <span style="color:#C00000">先看条件</span>；蓝色提醒 <span style="color:#1F6FEB">注意符号</span>。

| 项目 | 说明 |
|---|---|
| $a$ | 示例 |
| $b$ | 示例 |

> [!TIP]
> 先看条件，再代入。

![图 p1-1](figures/page-001-figure-1.png)

脚注[^1]

[^1]: 这是一个脚注。

<!-- page:2 -->

## 例 1

题号在行首：3\. 设 $a>0$，比较 $a$ 与 $\frac{1}{a}$。

行内代码 `\input{...}` 原样保留；代码块不参与渲染：

```text
\input{test}
```

涂改留档：正文写改后结果。<!-- 原读法: 3 -->
````

## 7. 正确 / 错误对照

| 场景 | 正确 | 错误 |
|---|---|---|
| 页锚点 | `<!-- page:1 -->` | 漏写、重复、跳号、前面有标题 |
| 数学 | `$x^2$`、`$$...$$` 独立成段 | `\(x^2\)`、整段推导塞进行内 |
| 颜色 | `<span style="color:#C00000">重点</span>` | `<font color="red">`、`style="color:red"`、嵌套 span |
| 表格 | 管道表，列数一致 | grid 表、HTML 表、少列/多列、分隔行不一致 |
| 图形 | `![](figures/page-003-figure-1.png)` | 网络图片、绝对路径、TikZ 代码 |
| 题号 | `13\. 设…` | `13. 设…`（被渲染成列表） |
| 提示块 | `> [!TIP]` 单独一行 | `[!tip]`、写在正文中间 |
| 代码 | 反引号或代码块包住 `\input` | 正文裸写 `\input` |
| 文件头 | 直接以页锚点开头 | YAML `---`、`<style>` |
| 页眉页脚 | 不转录 | 抄入“第 3 页”“课程名” |
| 涂改 | `<!-- 原读法: 3 -->` | 删除线、下划线 |
| 存疑 | `<!-- 存疑: 等号有涂改 -->` | 直接猜、不标记 |
| 脚注 | `[^1]` + `[^1]: ...` | HTML `<sup>` 模拟 |
| 空白页 | 保留页锚点 | 跳过该页 |

## 8. 验收清单

| 检查项 | 方式 |
|---|---|
| `final/` 含 `note.md`、`manifest.json`、`figures/`、`review.md` | 自动/人工 |
| `note.md` 为 UTF-8、LF、无 BOM，末尾一个换行 | mdcheck |
| `mdcheck` 返回 0 error | 自动 |
| 页锚点数量等于 `pages.json` 页数，从 1 连续 | mdcheck |
| 正文没有 YAML、`:::`、`{.x}`、`<mark>`、`<u>`、grid/HTML 表 | mdcheck |
| 所有 `![]()` 指向 `draft/figures/` 下真实文件，最终复制到 `final/figures/` | mdcheck + finalize |
| 颜色只用六色板，span 成对且不嵌套 | mdcheck |
| 每张管道表的表头、分隔行、数据行列数一致 | mdcheck |
| 行首题号已转义（`13\.`），真正的列表保持列表 | warning + 人工 |
| 所有 `$`/`$$` 成对，独立公式未被拆断 | warning + 人工 |
| 存疑项已进入 `review.md`；游离旁注独立成段，未并入公式 | 自动 + 人工 |
| 页眉、页脚、页码、格线未进入正文 | 人工 |
| 空白页保留锚点且未编造内容 | 自动 + 人工 |
| 多栏按阅读顺序，分栏不确定已标记 | 人工 |
| 印刷体归属不确定已标记 | 人工 |
| `**?**`、存疑、低置信页、涂改原读法都已进入 `review.md` | 自动 |
| `manifest.json` 的 `pages` 等于锚点数，`md_sha256` 与 `note.md` 一致 | finalize |
| 图形裁图只含图形，不含页眉页码格线 | 人工 |

## 9. `mdcheck` 错误码

### Errors

| 错误码 | 含义 | 处理 |
|---|---|---|
| `no-pages` | 没有任何页锚点 | 每页第一行补 `<!-- page:N -->` |
| `page-anchor-first` | 页锚点前有内容 | 把锚点移到第一行 |
| `page-order` | 页号重复或不递增 | 修正片段页号 |
| `page-start` | 不是从 1 开始 | 从 1 重新编号 |
| `page-gap` | 页号不连续 | 补缺页或修正页号 |
| `page-count` | 与 `pages.json` 不一致 | 补/删片段 |
| `yaml` | 文件以 YAML 头开始 | 删除 frontmatter |
| `pandoc-div` | 出现 `:::` div | 改为普通 Markdown |
| `pandoc-attr` | 出现 `{.x}` 属性语法 | 删除属性 |
| `html-tag` | 出现 span 之外的 HTML | 改为纯 Markdown |
| `grid-table` | 出现 grid 表 | 改管道表 |
| `mermaid` | 出现 Mermaid 代码块 | 改文字/裁图 |
| `tikz` | 出现 TikZ 命令 | 裁图，不写绘图代码 |
| `unbalanced-span` | `<span>` 数量不等 | 补齐或删除 |
| `bad-color` | 颜色不在六色板 | 改用规定色值 |
| `bad-span` | span 写法不受支持 | 改成 `style="color:#RRGGBB"` |
| `nested-span` | span 嵌套 | 拆成相邻 span |
| `bad-callout` | 提示块格式错误 | 写成单独一行 `> [!TYPE]` |
| `blacklisted-command` | 代码之外出现危险 TeX 命令 | 用行内代码包住或删除 |
| `table-width` | 表头/分隔行/数据行列数不一致 | 补齐或删除单元格 |
| `external-image` | 引用网络图片或绝对路径 | 改为本地 `figures/...` |
| `image-outside-figures` | 图片不在 `draft/figures/` | 裁图到 `draft/figures/` |
| `missing-image` | 图片链接指向不存在的文件 | 修链接或补图 |
| `image-not-file` | 图片路径存在但不是文件 | 检查是否误写目录 |
| `encoding` | 不是 UTF-8 | 用 UTF-8 保存 |
| `bom` | 文件带 BOM | 另存为无 BOM |
| `crlf` | 使用 CRLF | 改为 LF |
| `trailing-space` | 行尾有空白 | 删除 |
| `final-newline` | 末尾不是恰好一个换行 | 修正文件末尾 |

### Warnings

| 警告码 | 含义 | 处理 |
|---|---|---|
| `line-number` | 行首 `N.` 可能被渲染成列表 | 题号转义；真正列表人工确认 |
| `math-unpaired` | 某段 `$` 数量可疑 | 人工核对 |
| `pages-json-missing` | 缺页清单，未自动核对页数 | 重新摄取或人工核对 |

warnings 不影响 exit code，但应写进 `review.md` 并人工确认。脚注是允许的语法，不会产生错误码。
