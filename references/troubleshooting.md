# 故障排查

JSON 页报错时按 `blocks[0]` 等从零开始的位置修正，确认反斜线双写、每块只有一个内容键、表格各行等宽。`page` 接收数组，工作室还可打开带页码的存档。可通过 [单项示例](json.md) 确认可用键。

先跑 `doctor.py`；它通过后再按阶段排查。错误码来自 `checks/mdcheck.json` 或脚本 stderr。

## 1. 初始检查

| 现象 | 处理 |
|---|---|
| `skill-integrity` FAIL | skill 文件缺失或被修改；重新解压/安装，不要继续 |
| `selftest-image` FAIL | `assets/selftest.png` 损坏；重新解压 skill |
| `pillow` FAIL | 安装依赖：`pip install -r requirements.txt` |
| `pdf-engine` warn | 纯图片任务可继续；处理 PDF 前安装 `pypdfium2` |
| `work-writable` FAIL | 换有写权限的项目位置 |
| 读图自检失败 | 当前模型/环境不能读图；停止 |

## 2. 摄取与项目

| 现象 | 原因/处理 |
|---|---|
| `input not found` | 检查 `--input` 路径 |
| `unsupported input` | 只支持 PNG/JPEG/WebP/TIFF/BMP/PDF；先转换 HEIC/RAW |
| `no supported scans` | 目录里没有顶层图片/PDF；子目录不会递归 |
| `PDF 加密或损坏` | 先解密或修复 PDF；不要跳过 |
| `PDF has no pages` | 文件损坏；重新导出 |
| `--work must be new or empty` | 一个项目一份文档；换新目录，不要复用旧项目 |
| 项目名已存在 | 自动模式会自动加 `(1)`；显式 `--work` 下请换路径 |
| 低分辨率 warning | 小字可能误读；重新扫描或人工复核 |
| 近空白 warning | 可能确实是空白页；确认后只保留页锚点 |

## 3. 组装

| 现象 | 处理 |
|---|---|
| `missing pages: 3` | 补 `transcripts/page-003.md` 和 `.json`；不要跳过 |
| `unexpected pages` | 删除多余片段，或检查页号 |
| 第一行不是页锚点 | 把 `<!-- page:N -->` 放到第一行 |
| marker/filename 不一致 | 三处页号必须一致：文件名、marker、json.page |
| confidence 非法 | 写 0–1 的数字 |
| `note.md already exists` | 确认要覆盖后加 `--force`；旧稿会备份 |
| `pages.json` 无效 | 重新 `ingest`，不要手改 |

## 4. `mdcheck` 错误码

### 页与编码

| 错误码 | 含义 | 处理 |
|---|---|---|
| `no-pages` | 没有页锚点 | 每页第一行补 `<!-- page:N -->` |
| `page-anchor-first` | 页锚点前有内容 | 把锚点移到第一行 |
| `page-order` | 页号重复或不递增 | 修正片段页号 |
| `page-start` | 不是从 1 开始 | 从 1 重新编号 |
| `page-gap` | 页号不连续 | 补缺页或修正页号 |
| `page-count` | 与 `pages.json` 页数不一致 | 补/删片段，重新摄取 |
| `encoding` | 不是 UTF-8 | 用 UTF-8 保存 |
| `bom` | 文件带 BOM | 另存为无 BOM UTF-8 |
| `crlf` | 使用了 CRLF | 改为 LF |
| `trailing-space` | 行尾有空格/制表符 | 删除行尾空白 |
| `final-newline` | 末尾不是恰好一个换行 | 修正文件末尾 |

### 语法与结构

| 错误码 | 含义 | 处理 |
|---|---|---|
| `yaml` | 以 YAML frontmatter 开头 | 删除 frontmatter |
| `pandoc-div` | `:::` div | 改普通 Markdown |
| `pandoc-attr` | `{.x}` 属性 | 删除属性 |
| `html-tag` | 表格块外出现不支持的 HTML | 使用 Markdown、六色标记或独立的受限 HTML 表格 |
| `grid-table` | grid 表 | 改管道表 |
| `mermaid` | 非静态流程图、围栏或符号错误 | 检查方向、箭头、括号和围栏，删除交互语句，必要时裁图 |
| `tikz` | TikZ 命令 | 裁图，不写绘图代码 |
| `unbalanced-span` | `<span>` 数量不匹配 | 补齐或删除 |
| `bad-color` | 颜色不在六色板 | 改用规定色值 |
| `bad-span` | span 写法不支持 | 改成 `style="color:#RRGGBB"` |
| `nested-span` | span 嵌套 | 拆成相邻 span |
| `bad-callout` | 提示块格式错误 | 写成单独一行 `> [!TIP]` |
| `blacklisted-command` | 代码外有危险 TeX 命令 | 用行内代码包住或删除 |

### 表格与图片

| 错误码 | 含义 | 处理 |
|---|---|---|
| `table-width` | 管道表的表头、分隔行或数据行列数不一致 | 补齐或删除单元格 |
| `html-table` | HTML 表格的标签、跨度或展开后的列数不合法 | 对照报错行与[表格规范](output-spec.md#表格)修正 |
| `external-image` | 网络图片或绝对路径 | 改本地 `figures/...` |
| `image-outside-figures` | 图片不在 `draft/figures/` | 用 `crop.py` 裁到 `draft/figures/` |
| `missing-image` | 图片不存在 | 检查路径和文件名 |
| `image-not-file` | 图片路径存在但不是文件 | 检查是否误写目录 |

### Warnings

| 警告码 | 含义 | 处理 |
|---|---|---|
| `line-number` | 行首 `N.` 可能被渲染成列表 | 如果是题号，写成 `N\.`；真正列表可保留 |
| `math-unpaired` | 某段未转义 `$` 数量可疑 | 人工检查 `$`/`$$` 是否成对 |
| `pages-json-missing` | 缺页清单，页数未自动核对 | 尽量重新摄取 |

warning 不阻断交付，但应在 `review.md` 中保留并人工确认。

## 5. 交付与清理

| 现象 | 处理 |
|---|---|
| `mdcheck failed; fix...` | 修正逐页片段后重新 `assemble --force`，再 `finalize` |
| `manifest says N pages` | 重新 `assemble --force`，不要手改 manifest |
| `figure not found` | 把图裁到 `draft/figures/`，链接写 `figures/...` |
| `final already exists` | 加 `--force`；旧 final 会备份 |
| `final deliverable is incomplete` | 先修复并重新 `finalize`，不要直接 `--force` |
| `--include-input` 警告 | 确认原始扫描另有备份 |
| 旧数字目录未处理 | 旧布局不识别；手动迁移或重新建项目 |

## 6. 归档与重组

| 现象 | 处理 |
|---|---|
| `requires a released note bundle` | 使用已通过检查并发布的目录 |
| `note.md does not match manifest` | 从原项目重新交付，或找回未被改动的包 |
| `missing or linked figure` | 恢复包内对应的实际图片文件 |
| `invalid page range` 或 `duplicate page` | 使用当前包的页号，检查页范围和重复页 |
| `missing footnote definition` 或 `duplicate footnote definition` | 修正源片段里的脚注并重新发布 |
| `output directory must be outside` | 选择输入包之外的输出目录 |
