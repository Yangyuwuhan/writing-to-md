---
name: writing-to-md
description: 把清晰的手写图片或多页 PDF 忠实转录成 Markdown，保留公式、表格和裁图。交付可移植的笔记包，支持归档、按页拆分和合并。
---

# 手写笔记转 Markdown

适合平整扫描、清晰照片和手写与印刷体混排的笔记。强透视、弯曲或反光严重的输入先预处理。保留原文语言和证据，不解题、纠错、翻译、总结或重绘。默认在本地处理扫描件。

## 转录流程

命令中的 `python` 使用同一个已准备好的解释器，`<skill>` 是技能目录。安装方式、路径和参数见[操作手册](references/operations.md)。

1. 运行 `python <skill>/scripts/doctor.py`。通过后打开 `assets/selftest.png` 并读出图中的 SELFTEST 编号。
2. 运行 `python <skill>/scripts/ingest.py --input "<扫描文件或目录>"`。使用输出的 `project` 路径作为后续 `--work`，按页处理 `pages/` 中的图片。
3. 按[逐页识别提示](references/prompts/recognize.md)写入 `transcripts/`，按[输出规范](references/output-spec.md)处理公式、颜色、表格和图片。每页保留页锚点。导入页数超过 10 页时，宿主允许分派且子代理能读图、写入共享项目目录的，应启动子代理，每个负责约 10 个连续页。按[并行转录](references/operations.md#并行转录)分派和验收。无法分派时由主 Agent 逐页处理。
4. 运行 `python <skill>/scripts/assemble.py --work "<project>" --title "<标题>"`，再运行 `mdcheck.py --work "<project>"`。发现转录错误时修改逐页片段，再用 `assemble.py --force` 重新组装。交付校验读取组装稿。格式检查通过后仍可保留手稿疑点。
5. 运行 `python <skill>/scripts/finalize.py --work "<project>"`。将输出的笔记包路径和入口文件 `README.md` 交给用户，提醒有待核对事项时打开审核说明。

读图自检失败、技能文件缺失或哈希不符、输入无法读取或确定页数、导入后页数矛盾且重新导入仍无法解决，或者整页无法辨认时，停止并报告原因。只有局部无法辨认时，按逐页识别提示标注后继续。

## 归档和重组

已交付的笔记包可以直接用 `package.py archive` 归档、用 `split` 按页拆分，或用 `merge` 合并。具体命令见[操作手册](references/operations.md#归档与按页重组)，报错处理见[故障排查](references/troubleshooting.md)。
