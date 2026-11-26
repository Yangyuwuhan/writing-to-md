# 操作手册

主流程见 `SKILL.md`，格式见 `output-spec.md`，边界见 `boundaries.md`。

## 1. 安装与解释器

在 skill 根目录运行对应的安装脚本：

```bash
./install.sh
```

安装脚本会在 skill 目录创建 `.venv`，之后统一用：

```bash
PY=<skill>/.venv/bin/python
$PY <skill>/scripts/doctor.py
```

如果依赖已经装在系统 Python 里，也可以把 `PY` 设为 `python3`。Windows 使用安装脚本输出的 `.venv\Scripts\python.exe`。命令分开执行时，把 `$PY`、`$PROJECT` 替换成实际路径。

`doctor` 检查 Python、Pillow、PDF 引擎、skill 文件哈希、自检图、工作目录和磁盘空间。同一 session 内通过一次即可跳过；换 session、换机器或重新解压后必须重跑。

## 2. 项目命名

### 自动创建

```bash
$PY <skill>/scripts/ingest.py --input <扫描文件或目录>
```

- 默认在当前目录下创建 `<输入名>/`；输入是文件时用文件名 stem，输入是目录时用目录名。
- 同名已存在时自动创建 `<名称> (1)/`、`<名称> (2)/`，不覆盖、不混入旧项目。
- `--name` 可指定名称；`--root` 可指定父目录。
- 命令输出 `project=/绝对路径`。

### 指定目录

```bash
$PY <skill>/scripts/ingest.py --input <扫描> --work <项目目录>
```

`--work` 必须是新目录或空目录；已存在且非空时直接失败。一个项目只放一份文档，不要复用旧项目。

## 3. 一次完整转录

```bash
PROJECT=<ingest 输出的路径>

$PY <skill>/scripts/ingest.py --input <扫描>          # 得到 $PROJECT
# 逐页识别，写 transcripts/page-NNN.md 和 .json
$PY <skill>/scripts/assemble.py --work "$PROJECT" --title "课堂笔记"
$PY <skill>/scripts/mdcheck.py --work "$PROJECT"
$PY <skill>/scripts/finalize.py --work "$PROJECT"
```

最终位置：

```text
$PROJECT/final/
  note.md
  manifest.json
  figures/
  review.md
```

`finalize` 会打印 `output=/绝对路径/final`。给用户的回复必须包含这个绝对路径，并列出 `note.md`、`manifest.json`、`figures/`、`review.md`。

## 4. Worker 提示词

主 agent 可以按页范围分给多个 worker。给每个 worker 的提示词至少包含：

```text
你是 writing-to-md 的识别 worker。
项目目录：<绝对路径>
本次负责页：<起始页>-<结束页>
逐页读取 <项目>/pages/page-NNN.png，按
<skill>/references/prompts/recognize.md 的规则转录。
每页写：
  <项目>/transcripts/page-NNN.md
  <项目>/transcripts/page-NNN.json
只写这两个文件，不改其他页、不运行清理命令。
页号必须与文件名一致；第一行是 <!-- page:N -->。
看不清写 **?**，不要猜；失败时报告页号，不要伪造内容。
```

注意：

- 一个 worker 一次只读一页，读完立即落盘，不要把 10 页图同时塞进上下文。
- 多个 worker 可以并行写不同的 `page-NNN.*`，不要写同一个文件。
- 全部 worker 完成后再运行 `assemble`；缺页会直接失败，不要用“跳过缺页”绕过。
- 如果某页失败，先补该页，不要重新识别全部页。

## 5. 失败恢复

| 情况 | 处理 |
|---|---|
| `ingest` 中途失败 | 项目里可能留下部分 pages；不要继续 assemble，删除/重命名该项目后重新 `ingest` |
| 缺 `pages.json` | 重新 `ingest`，不要手工拼 pages.json |
| 缺片段/页数不符 | 补 `transcripts/page-NNN.md`；不要用 `--force` 跳过 |
| 页锚点错误 | 改片段第一行，再 `assemble --force` |
| `mdcheck` 有 error | 改片段或 `draft/figures`，再 `assemble --force`，不要只改 `draft/note.md` |
| `mdcheck` 有 warning | 人工核对；warning 不阻断交付 |
| `finalize` 拒绝 | 看它列出的 manifest/页数/图片问题；不要用 `--allow-errors` 掩盖结构问题 |
| `finalize` 已存在 | 确认要覆盖后加 `--force`；旧 `final/` 会备份为 `final.backup-*` |
| `cleanup` 拒绝 | 交付不完整；先修复并重新 `finalize`；`--force` 只用于明确知道后果时 |

`--allow-errors` 只用于“内容有错误但需要先拿到草稿”的场景；它会写 `released: false`，`cleanup` 默认不会清理这种交付。

## 6. 打包与交付

确认 `final/` 后：

```bash
cd <project>
zip -r "<project 名>-markdown.zip" final
```

交付回复模板：

```text
已生成：<project>/final/
  - note.md
  - manifest.json
  - figures/（N 个文件，或“无”）
  - review.md

打包：把 final/ 整个目录压缩即可。
```

不要把 `draft/`、`pages/`、`transcripts/` 一起打包；这些是中间产物。

## 7. 清理

```bash
$PY <skill>/scripts/cleanup.py --work "$PROJECT"            # 预演
$PY <skill>/scripts/cleanup.py --work "$PROJECT" --apply    # 删除 pages/transcripts/draft/checks
```

- 默认保留 `final/`、`input/`、`project.json`。
- `--include-input` 删除原始扫描副本，不可恢复；确认另有备份再用。
- `--keep transcripts` 等可保留某个中间目录。
- 交付不完整时默认拒绝；`--force` 才允许。
- 旧数字目录布局（`00-inbox` 等）不识别、不删除；需要时手动处理。

## 8. 隐私

- 扫描件默认只在本机处理，不上传。
- `input/` 是副本；`cleanup` 默认保留。
- 敏感材料建议交付后确认 `input/` 是否需要保留。
- 不要把含个人信息的整页原图放进 `final/`；`final/figures/` 只放正文引用的裁图。
