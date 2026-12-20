# writing-to-md 3.0 · 实验版

用能看图的 Agent 阅读笔记，一次提交每页内容。程序负责校验、归档、裁图、着色和生成 Markdown。默认快速审核，疑点单独列在 `review.md`，不改写原稿。

## 开始使用

下载实验包，解压到独立的技能目录，保持 `writing-to-md/SKILL.md` 可见。请保留旧版项目原件。此版只接受 V3 项目和页数组，不自动迁移。单独交付的 Markdown 可以继续阅读。

| 环境 | 安装 | 后续使用的 Python |
| --- | --- | --- |
| Windows PowerShell | `.\install.ps1` | `.\.venv\Scripts\python.exe` |
| macOS / Linux | `bash install.sh` | `.venv/bin/python` |

需要 Python 3.10+ 与 Pillow 10.0+。PDF 导入另需 pypdfium2 4.30+。仅有图片时安装命令可加 `-ImagesOnly` 或 `--images-only`。已有合适的解释器也可以运行 `python -m pip install -r requirements.txt`。工作室使用本机浏览器和包内前端依赖，无需安装 Node.js。模型及读图功能由宿主提供。

安装自检只检查 `skill.json` 中 `required_files` 列出的关键文件是否存在。修改脚本、提示词、样式或换行符后可直接运行。只有关键文件的路径或清单范围变化时，才需要编辑这份列表。

Agent 直接按 [SKILL.md](SKILL.md) 操作。下文 `python` 指向已安装依赖的解释器。

```bash
python scripts/doctor.py
python scripts/flow.py start --input "笔记.pdf" --work "新项目" --rule study
```

读取项目的 `rule/RULE.md`，对照 `pages/page-001.png` 等页图，在 `incoming/` 逐页写 `page-001.json` 等文件。

```json
[
  {"question":"当 $b\\mid a$ 时，称 $b$ 是 $a$ 的一个【【red:因数】】。","label":"例1"},
  {"solution":["由定义可得","$$a=kb$$"],"ink":"red"},
  {"text":"结果为 3。","doubt":"原写 2，后改为 3。"}
]
```

```bash
python scripts/flow.py batch --work "新项目"
python scripts/flow.py finish --work "新项目" --title "学习笔记"
```

从 `final/README.md` 打开笔记和报告，分享时保留同级 `figures/`。每次重交自动备份，批量提交逐页独立处理。快速审核允许带疑点交付。自动检查无法证明公式及手写内容全部正确。

## 规则和预览

| 规则 | 适用范围 | Agent | 用户手册 | 结构约束 |
| --- | --- | --- | --- | --- |
| 学习 study | 正文、标题、图表、题解、定义、定理、命题与证明等 14 项 | [RULE](rules/study/RULE.md) | [GUIDE](rules/study/GUIDE.md) | [Schema](rules/study/schema.json) |
| 日常 daily | 正文、日期与保留原标签的补充 | [RULE](rules/daily/RULE.md) | [GUIDE](rules/daily/GUIDE.md) | [Schema](rules/daily/schema.json) |

Windows 可双击 `Studio.cmd`。也可运行 `python scripts/studio.py --open`，只监听本机。复制内置规则、添加模块，调整原稿识别提示和排版，切换 JSON、Markdown、预览和文档。保存后生成两份文档与 Schema，试排的私人正文不会写入规则。用户库默认位于 `~/.writing-to-md`，已导入项目使用各自快照。

[项目与复核操作](references/operations.md) · [自定义和交付格式](references/output-spec.md) · [测试方法](references/testing.md) · [常见问题](references/troubleshooting.md) · [许可证](LICENSE)

实验包不含个人笔记、模型输出或私有用户库。
