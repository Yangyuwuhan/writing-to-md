# writing-to-md

把扫描的手写笔记（图片或多页 PDF）忠实转录成可移植的 Markdown 文档。

适合课堂笔记、错题本、手写推导、带公式/表格/草图的页面。输出是普通 Markdown + LaTeX 数学 + 少量 HTML 颜色 + 本地图片，能直接用 Typora、Obsidian、VS Code 等阅读器打开。

## 特性

- 逐页转录，每页保留 `<!-- page:N -->` 页锚点，可追溯回原扫描页。
- 公式用 `$...$` / `$$...$$`；颜色用固定六色 `<span>`；表格用管道表；图形裁成本地图片。
- 看不清写 `**?**`，字形可疑写 `<!-- 存疑: ... -->`，涂改保留 `<!-- 原读法: ... -->`，最后统一进入审核说明。
- 自动建立独立项目目录：输入名已存在时自动加 `(1)`、`(2)`，不同文档不会混在一起。
- `assemble` 要求每一页都有片段；`mdcheck` 做格式检查；`finalize` 只有检查通过才发布；`cleanup` 只清理完整交付后的中间产物。
- 只依赖 Python、Pillow 和 pypdfium2；不需要 Pandoc、TeX、浏览器或字体。

## 环境要求

- Python 3.10+
- 依赖见 `requirements.txt`：
  - `pillow`
  - `pypdfium2`（处理 PDF 输入时需要）

## 安装

```bash
git clone https://github.com/Yangyuwuhan/writing-to-md.git
cd writing-to-md

./install.sh
# Windows 使用 install.ps1
```

`install.sh` 会在当前目录创建 `.venv`。之后统一用：

```bash
PY=.venv/bin/python
$PY scripts/doctor.py
```

也可以不用安装脚本，直接把依赖装进当前 Python：

```bash
pip install -r requirements.txt
PY=python3
```

## 快速开始

### 1. 检查环境

```bash
$PY scripts/doctor.py
```

`doctor` 会检查 Python、Pillow、PDF 引擎、skill 文件完整性、自检图和磁盘空间。

通过后读一下 `assets/selftest.png`，确认当前模型能读图。读不出来就停止。

### 2. 建立项目并预处理

```bash
$PY scripts/ingest.py --input <扫描文件或目录>
```

默认在当前目录下创建以输入命名的项目；同名已存在时自动变成 `名称 (1)`、`名称 (2)`。命令会打印：

```text
project=/绝对路径/项目名
```

### 3. 识别每一页

按 `references/prompts/recognize.md` 的规则读 `pages/page-NNN.png`，写：

```text
transcripts/page-NNN.md    第一行 <!-- page:N -->
transcripts/page-NNN.json  {"page": N, "confidence": 0.9}
```

页数多时可按页范围分给多个 worker；每个 worker 建议 5–10 页，逐页读图、逐页落盘。

### 4. 组装与检查

```bash
$PY scripts/assemble.py --work "<project>" --title "课堂笔记"
$PY scripts/mdcheck.py --work "<project>"
```

`assemble` 会检查页数、页号和片段完整性；`mdcheck` 会检查编码、页锚点、禁用语法、颜色、表格和图片范围。

### 5. 发布

```bash
$PY scripts/finalize.py --work "<project>"
```

成功后会打印：

```text
output=/绝对路径/项目名/final
```

### 6. 清理（可选）

```bash
$PY scripts/cleanup.py --work "<project>"            # 预演
$PY scripts/cleanup.py --work "<project>" --apply    # 删除中间产物
```

默认保留 `final/` 和 `input/`。确认原始扫描另有备份后，才加 `--include-input`。

## 项目结构

```text
<project>/
  project.json
  input/                原始扫描副本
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
  checks/
    questions.md
    mdcheck.json
    zoom-page-003.png
  final/
    note.md
    manifest.json
    figures/
    review.md
```

最终交付是 `final/`，打包时只压缩这个目录即可。

## 文档

- [`SKILL.md`](SKILL.md)：主流程和关键规则。
- [`references/boundaries.md`](references/boundaries.md)：适用/不适用/需预处理、规模、语言、隐私和停止条件。
- [`references/output-spec.md`](references/output-spec.md)：输出格式、manifest schema、样例、验收清单和错误码。
- [`references/operations.md`](references/operations.md)：安装、项目命名、worker 提示词、失败恢复和打包。
- [`references/troubleshooting.md`](references/troubleshooting.md)：常见错误和修复。
- [`references/prompts/recognize.md`](references/prompts/recognize.md)：整页识别提示词。

## 边界

- 适合平整扫描、清晰照片、单页或多页 PDF；多栏按阅读顺序转录。
- 不适合强透视/弯曲拍照、需要 PDF 排版或图像重绘、印刷书批量 OCR、解题或翻译。
- 页数越多，识别 token 和时间近似线性增长；建议单项目不超过 30 页，超出按章节拆分。
- 颜色和公式的最终渲染取决于阅读器；交付以 Markdown 源码和本地图片为准。

## 开发

修改脚本或文档后，重新生成完整性清单：

```bash
python3 scripts/build_skill_manifest.py
```

运行 smoke test：

```bash
.venv/bin/python tests/smoke.py
```

`skill.json` 记录核心文件的 SHA-256，`doctor` 会校验；如果改了文件却忘记重建，`doctor` 会报 `skill-integrity` 失败。

## 许可

本项目使用 GNU Affero General Public License v3.0，详见 [LICENSE](LICENSE)。
