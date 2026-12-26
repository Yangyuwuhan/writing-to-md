# 转录、复核与版本操作

从 Skill 根目录运行命令。把 `python` 换成[安装时使用的解释器](../README.md)，把 `../原稿` 和 `../笔记项目` 换成实际路径。以下例子中的页码、版本和裁框都需要按项目替换。

## 安装选项

`python install.py` 会在技能目录中创建或复用 `.venv`，安装 [requirements.txt](../requirements.txt) 中的依赖并执行 `doctor.py`。后续命令用安装完成时打印的 Python 路径。可用 `python install.py --help` 查看选项。

- 只转图片时用 `python install.py --images-only`，只安装 Pillow 10.0+。已装的 PDF 引擎会保留。
- 默认使用虚拟环境中的 pip，也可加 `--uv` 使用已安装的 `uv pip`。如果系统 Python 缺少 `ensurepip`，安装器会自动选用可用的 uv。在 Ubuntu 上也可以为当前 Python 安装对应的 `python3-venv` 软件包。
- 离线安装前，在与目标环境的操作系统、架构和 Python 版本匹配的联网机器上运行 `python -m pip download --only-binary=:all: -r requirements.txt -d vendor/wheels`。将这个目录复制到目标技能目录下。只要 `vendor/wheels/` 存在，安装器就只从其中查找依赖。
- 已有独立环境时，可直接使用该解释器运行 `python -m pip install -r requirements.txt` 和 `python scripts/doctor.py`。PDF 需要 pypdfium2 4.30+。

## 新建项目

```bash
python scripts/flow.py start --input "../原稿" --work "../笔记项目" --rule study
```

- `--input` 接受 PDF、PNG、JPG/JPEG、WEBP、TIF/TIFF、BMP 或目录。目录只读顶层，文件名按数字自然排序，例如 `2.png` 在 `10.png` 之前。PDF 和多帧图片按页或帧展开。检查返回的页数及 `warnings`，尤其注意被忽略的文件和近空白页。
- `--work` 指向新目录或空目录。原件副本放入 `input/`，页图放入 `pages/`。工作目录不要和原稿或 Skill 目录混用。已经有 V3 项目时直接查状态。
- 按需替换 `--rule study` 或加 `--review-mode focused`、`--review-mode full`。创建时会保存规则和模块快照。后续改用户库不会改变该项目。

**在提交前完成读图。** 打开返回的 `rule.document`，按 `page_list` 看原图，把每页的 JSON 数组写到 `output` 指定的目录。例如 `pages/page-001.png` 对应 `incoming/page-001.json`。`start` 不会代替 Agent 识别文字。格式见[页数组示例](output-spec.md)。

## 提交和续做

首次提交已经写好的页数组，然后检查进度。

```bash
python scripts/flow.py batch --work "../笔记项目"
python scripts/flow.py status --work "../笔记项目"
```

`batch` 默认扫描 `incoming/` 下的 `page-NNN.json`，**不会自动跳过已接收的页**。用 `--dir` 可改用另一个页数组目录。某一页失败不撤销同批其他成功页，先看 `submitted` 和 `failed`。若出现 `review_error`，先核实哪些页已经接收，再单独生成复核材料。

| 状态字段 | 如何处理 |
| --- | --- |
| `completed`、`pending`、`issues` | 顶层 `pending` 是未通过当前页检查的页。结合 `issues` 区分缺稿、缺图和无效稿件 |
| `ready` | 表示当前项目的页级检查结果。最终格式检查和目视复核要求由 `finish` 确认 |
| `visual_review.pending` | 当前模式下还需要目视复核并登记的页 |
| `visual_review.unreviewed` | 所有未登记页。快速审核下非空也可以交付 |

按场景选择一条命令。只想修复首次退回的第 2、5 至 7 页时，改好页数组后执行第一条。要替换已接收的第 4 页时才用第二条。

```bash
python scripts/flow.py batch --work "../笔记项目" --pages "2,5-7"
python scripts/flow.py batch --work "../笔记项目" --pages "4" --force
```

也可用 `python scripts/flow.py page --work "../笔记项目" --page 3 --file "../笔记项目/incoming/page-003.json"` 提交单页。省略 `--file` 时从标准输入读取。已知图表数时，单页可加 `--figures 2 --tables 1`，批量用 `--figures "3=2" --tables "3=1"`。插图按不同裁框计，表格按块计，含流程图和裁切表格。裁切表格不重复计入插图。

## 审核与交付

```bash
python scripts/flow.py finish --work "../笔记项目" --title "学习笔记"
```

`finish` 从 `transcripts/` 的当前规范页重新生成草稿，执行检查后交付。只修改 `incoming/` 未重交的内容不会生效，直接修改 `draft/note.md` 也不会保留。

| 模式 | 自动检查通过后，还需核对哪些页 |
| --- | --- |
| `quick` 默认 | 无。疑点和警告仍写入报告 |
| `focused` | 含 `doubt`、页级警告或裁图的页。成稿检查可能再补充需要复核的页 |
| `full` | 全部页，含空白页 |

可以在 `finish` 临时加 `--review-mode focused` 或 `--review-mode full` 提高等级，不能降级。重试要带上相同的选项，`status` 显示的仍是项目原设定。

重点或完整模式下，若 `batch` 已返回 `review.preview`，可以在交付前打开它，先完成下列复核步骤。若 `finish` 提示待目视复核，打开更新后的 `checks/visual-review.html`，对照原页、文字、裁框和版本差异。需要重新生成指定页对照时可用以下命令。

```bash
python scripts/flow.py review --work "../笔记项目" --pages "2,4"
```

确认真实看过当前版本的第 2、4 页后，才登记这两页，再次运行原来的 `finish` 命令。

```bash
python scripts/flow.py review --work "../笔记项目" --checked "2,4"
```

生成面板和登记是两个动作。快速模式也可用 `batch --review` 为本批成功提交的页生成对照，审核等级不变。重交、改框、恢复版本或更改对应页图、规则快照后，旧登记会失效。重新核对需要复核的页。新生成的面板只显示本次选页，其他页有效的登记会保留。

本次返回 `released: true` 后交付整个 `final/`。已有 `final/` 时，确需重建才给 `finish` 加 `--force`。未指定 `--title` 时会沿用上次的标题。成功替换前，旧包会改名为 `final.backup-时间戳`。本次被拦截时不要把旧包当作新结果。

## 改框与恢复

**改框**　先生成目标页的对照，按框号调整。坐标依次是左、上、右、下，按整页宽高归一化到 0–1000。可重复传入 `--box`。同一页复用相同坐标的裁图会一起调整。

```bash
python scripts/flow.py reframe --work "../笔记项目" --page 4 --box "1=90,230,870,640" --force
```

**恢复**　先查版本列表，再把需要的版本恢复为新版本。以下示例恢复第 4 页的第 1 版。

```bash
python scripts/flow.py history --work "../笔记项目" --page 4
python scripts/flow.py restore --work "../笔记项目" --page 4 --revision 1 --force
```

改框与恢复都会更新当前规范页，**不会回写 `incoming/`**。接着改字时，从当前 `transcripts/page-004.doc.json` 取出 `blocks` 数组作为新的 `incoming/page-004.json`，编辑后只重交该页。不要直接覆盖规范页或把整个规范页对象拿去提交。

`history/page-NNN/vNNNN/` 保存各版本，普通提交含 `source.json`、规范页和 `meta.json`。校验退回的源稿和原因在同页 `rejected/`。统计可查 `python scripts/flow.py metrics --work "../笔记项目"`，口径见[测试方法](testing.md)。

## 归档、拆分与合并

使用完整的 V3 交付包，目标目录放在所有输入包外。下面的拆分示例适用于至少 6 页的笔记。合并时按拆分命令实际返回的 `outputs` 替换路径，同名目录可能带数字后缀。

```bash
python scripts/package.py archive "../笔记项目/final" --into "../资料库"
python scripts/package.py split "../笔记项目/final" --part 1-3 "上篇" --part 4-6 "下篇" --into "../资料库"
python scripts/package.py merge "../资料库/上篇" "../资料库/下篇" --title "合订本" --into "../资料库"
```

合并至少需要两份交付包。拆分和合并会重排页码、重写图片路径及脚注引用，同步疑点和复核范围。原包保留。

`python scripts/cleanup.py --work "../笔记项目"` 默认只预演。实际清理会移除页图、当前规范页、草稿和复核材料，影响后续编辑。需要继续改稿时保留完整项目。
