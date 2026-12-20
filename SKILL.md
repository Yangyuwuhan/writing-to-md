---
name: writing-to-md
description: 将手写或印刷笔记的 PDF、照片和扫描件按页忠实转录为 Markdown，保留公式、表格、流程图、笔色、图片和涂改说明。适用于学习笔记、日记、会议记录的转录、复核、重新排版与自定义转录规则。
---

# 笔记转录

从本技能目录执行命令。使用具备读图能力的模型。尊重原稿顺序、用词与错写，禁止补解、润色和猜测。

1. 使用 Python 3.10 或更高版本。首次使用运行 `bash install.sh`，Windows 运行 `.\install.ps1`。后续使用对应虚拟环境的 Python。运行 `python scripts/doctor.py` 并实际查看 [读图自检图](assets/selftest.png)。已有可用环境可直接自检。纯图片任务可忽略缺少 PDF 引擎的提示。
2. 用 `python scripts/flow.py start --input "扫描件" --work "新项目" --rule study` 导入。学习笔记用 `study`，日记、生活记录用 `daily`，用户指定规则时沿用其 ID。需要时用 `python scripts/rules.py list` 查看规则。默认快速审核，用户要求重点或全面目视复核时加 `--review-mode focused` 或 `--review-mode full`。
3. 只读返回的 `rule.document`，即项目内的 `rule/RULE.md`。依次看 `pages/page-NNN.png`，转录至 `incoming/page-NNN.json`，一页一个 UTF-8 数组。保留图表，按需放大。缺字影响数值或语义时不要拼接两端，保留确定的上下文，在所属块的 `doubt` 写明位置、原读法和可能读法。整页无法读图时报告，勿当作空白。
4. 多页可按需分工。只给各子代理页码范围、对应页图位置、输出目录和该份规则文档。让其仅写负责页的数组。主代理统一运行 `python scripts/flow.py batch --work "项目"`。只修复失败的页，用 `--pages 2,5-7` 重交。替换已接收的页需 `--force`，原版自动归档。
5. 运行 `python scripts/flow.py finish --work "项目"`。默认无需再次读图或登记。若要求目视复核，按提示打开 `checks/visual-review.html`，逐页对照原图、裁图和源稿。只对已经看过的当前版本运行 `python scripts/flow.py review --work "项目" --checked 2,5-7`，替换为实际页号。修订后重新核对这些页，再执行交付。
6. 交付整个 `final/`，提供 `README.md`、`note.md`、`review.md` 的位置，说明自动检查结果、实际目视范围和待确认项数量。原图与历史保存在项目目录。未经请求不要清理项目或上传笔记。

需要恢复旧稿、改框、提高审核等级或拆分合并时查[操作说明](references/operations.md)。创建规则用 `python scripts/studio.py --open` 复刻或新建，保留两套内置规则。[自定义与输出](references/output-spec.md)包含命令行方法。
