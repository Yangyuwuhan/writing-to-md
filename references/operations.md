# 操作手册

安装入口见[仓库 README](../README.md)，Agent 主流程见 [SKILL.md](../SKILL.md)。以下命令中的 `python` 代表同一个已安装依赖的解释器。若使用技能自带的安装脚本，解释器通常位于 Linux/macOS 的 `.venv/bin/python` 或 Windows 的 `.venv\Scripts\python.exe`。

## 项目目录和导入

通常用[四步流程](../SKILL.md#转录流程)。下列命令用于单独导入，例如调整 PDF 分辨率。`flow.py start` 会额外保存项目规则 `style.json`，单独导入时可自行放入该文件，缺省使用学术预设。

```text
python <skill>/scripts/ingest.py --input "<图片、PDF 或目录>"
python <skill>/scripts/ingest.py --input "<输入>" --work "<新建或空目录>"
```

仅扫描目录顶层的 PNG、JPEG、WebP、TIFF、BMP 和 PDF，按文件名自然排序。建议按页编号命名。摄取 HEIC 或 RAW 前先转为支持的格式，双页扫描必要时先拆为单页。PDF 可用 `--dpi` 调整转换分辨率，默认 300。自动建项目时，`--root` 指定父目录，`--name` 指定名称，冲突时自动追加序号。显式 `--work` 时使用新建或空目录。

| 目录 | 内容 |
|---|---|
| `input/` | 扫描件副本 |
| `pages/` | 逐页 PNG 和 `pages.json` |
| `transcripts/` | [JSON 页](json.md)及置信度。旧项目使用 Markdown 和可选的置信度文件 |
| `draft/` | 汇总正文、清单及裁图源 |
| `checks/` | 疑点、检查报告和放大复核图 |
| `final/` | 自包含的[交付包](output-spec.md#交付包) |

## 并行转录

以下分派模板适用于 JSON 项目。按宿主的并发上限分波启动。末批可少于目标页数，页面特别密集时可缩小批次。建议每项目不超过 30 页。

1. 主 Agent 先完成自检和导入，用 `pages/pages.json` 确定总页数，划分互不重叠的页段。调用前确认宿主允许分派，子代理能读取页图、技能文档并写入项目目录。
2. 为每个页段填好[子代理分派模板](prompts/recognize.md#子代理分派模板)，同时提供技能目录和项目目录的绝对路径。
3. 主 Agent 等任务结束，再对照 `pages.json` 逐页验收。用 `flow.py status --work "<项目>"` 核对页码、锚点与元数据，再人工检查正文和裁图。旧项目可缺少置信度文件。缺页或失败页由主 Agent 补做，或在原任务结束后重派。验收通过后由主 Agent 组装、校验并发布。

宿主没有可用子代理，或子代理无法访问同一个项目时，主 Agent 按相同的逐页规则处理。

## 裁图和复核

```text
python <skill>/scripts/crop.py --work "<项目>" --page 3 --bbox 300,700,2100,1500 --out draft/figures/page-003-figure-1.png
python <skill>/scripts/crop.py --work "<项目>" --page 3 --bbox-norm 120,340,260,380 --out checks/zoom-page-003.png --scale 2 --max-side 2200
```

`--bbox` 使用像素坐标，`--bbox-norm` 使用 0–1000 的归一化坐标，均按左、上、右、下排列。交付裁图和临时复核图放在不同目录。

## 组装和发布参数

- `assemble.py --work <项目> --title <标题>` 写组装稿。重建已有组装稿加 `--force`，旧稿保留备份。
- `mdcheck.py --work <项目>` 检查组装稿并写入 `checks/mdcheck.json`。
- `finalize.py --work <项目>` 生成 `final/`。已有交付需加 `--force` 才能替换，旧包会备份。仅在需要保留校验未通过的材料时使用 `--allow-errors`，其清单标为未发布。

## 归档与按页重组

```text
python <skill>/scripts/package.py archive "<项目>/final" --into "<知识库目录>"
python <skill>/scripts/package.py split "<笔记包>" --part 1-2 "第一部分" --part 3-5 "第二部分" --into "<输出目录>"
python <skill>/scripts/package.py merge "<第一部分>" "<第二部分>" --title "合并笔记" --into "<输出目录>"
```

每个输入都是已发布的笔记包，可以是项目的 `final/`、旧版交付包或此前的归档与重组结果。输出用标题命名，同名追加序号。使用时打开输出目录里的 `README.md`，移动或打包时带上整个目录。

拆分使用当前包里的页码，从 1 开始，范围包含两端。可以用 `3,1-2` 保留指定顺序，同一子包内页码不可重复。可重复传入 `--part` 输出多个子包。合并依照参数顺序读取整包。重组后的页码重新连续编号，源页记录保留在清单中。输入包保持原样。

## 清理和开发校验

```text
python <skill>/scripts/cleanup.py --work "<项目>"
python <skill>/scripts/cleanup.py --work "<项目>" --apply
```

首条命令只预演。默认保留 `final/`、`input/` 和 `project.json`。`--keep transcripts` 可保留片段，`--include-input` 会将扫描件副本加入清理范围，须先保证原始扫描有备份。仍有未重新发布的修改时，先发布再清理。

修改技能文件后运行 `python scripts/build_skill_manifest.py` 更新完整性清单，再运行 `python tests/smoke.py`。常见错误见[故障排查](troubleshooting.md)。
