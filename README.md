# writing-to-md · 笔记转 Markdown

**把手写笔记、课堂讲义和日记照片转成能搜索、能编辑的 Markdown。** 给能看图的 Agent 一份 PDF、几张照片或一个扫描件目录，它会按原稿顺序转录。你可以在正文里读公式、看插图，在单独的审核报告里查找需要回看原稿的地方。

例如，笔记里先写了「结果为 2」，划掉后改成「结果为 3」。正文保留「结果为 3」，报告记录原读法、页码和位置。遇到只有题目、没有解答的页面，Agent 会保留题目，不代写答案。

> **V3.0 实验版** · 需要支持读图、读写文件和执行命令的 Agent。读图模型由你使用的应用提供。安装脚本只配置本地处理工具。旧版项目请保留原件，V3 不自动迁移旧稿。

## 先试一页

已经安装 Skill 的话，把笔记照片和下面这句话一起发给 Agent。也可以先用[带切线图的导数笔记](tests/notebooks/inputs/A/2.jpg)，或从 [24 页模拟笔记与参考转录](tests/notebooks/README.md)里挑一页。

> 用 writing-to-md 按「学习」规则转录这张照片。保留原有公式、颜色和插图，看不清的地方记到审核报告。请把完整的交付目录和正文路径给我。

拿到结果后，从 **`final/README.md`** 打开笔记。`note.md` 是可编辑的正文，`review.md` 列出疑点、警告和登记过目视复核的页码。移动或分享时带上整个 `final/`，避免正文里的图片链接失效。

### 第一次安装

可[下载实验分支 ZIP](https://github.com/Yangyuwuhan/writing-to-md/archive/refs/heads/experiment/writing-rules-v2.zip)，解压后将包含 `SKILL.md` 的目录改名为 `writing-to-md`，放进 Agent 的技能目录。也可以在技能目录中用 Git 安装。

```bash
git clone --branch experiment/writing-rules-v2 --single-branch https://github.com/Yangyuwuhan/writing-to-md.git writing-to-md
cd writing-to-md
```

确认目录结构为 `writing-to-md/SKILL.md`。若应用没有自动发现技能，也可以把 [SKILL.md](SKILL.md) 的本地路径交给 Agent，让它从该目录执行命令。

| 系统 | 安装依赖 | 检查环境 |
| --- | --- | --- |
| Windows PowerShell | `.\install.ps1` | `.\.venv\Scripts\python.exe scripts/doctor.py` |
| macOS / Linux | `bash install.sh` | `.venv/bin/python scripts/doctor.py` |

- 需要 Python 3.10+ 和 Pillow 10.0+，读取 PDF 另需 pypdfium2 4.30+。安装脚本默认安装两项依赖。只转图片时可用 `.\install.ps1 -ImagesOnly` 或 `bash install.sh --images-only`。
- 已有可用的 Python 环境时，可用 `python -m pip install -r requirements.txt`。后续命令用同一个解释器运行。
- 自检会检查环境和关键文件是否存在。再让 Agent 实际读一下[自检图](assets/selftest.png)，确认它能看到图片里的内容。

## 从原稿到成稿

```mermaid
flowchart TD
    A["PDF 或图片"] --> C["创建项目并分页"]
    B["内置或自定义规则"] --> C
    C -->|"页图和 RULE.md"| D["Agent 逐页读图"]
    D -->|"每页一个 JSON 数组"| E["校验、裁图与排版"]
    C -->|"规则快照 rule.json"| E
    E -->|"只重交失败页"| D
    E -->|"快速审核 · 默认"| F["合并与自动检查"]
    E -->|"重点或完整审核"| G["目视复核并登记"]
    G --> F
    F -->|"还有待复核页"| G
    F -->|"检查通过"| H["正文、裁图与报告"]
```

**模型负责辨读，脚本负责排版。** 创建项目时，程序把原稿拆成页图，保存当前规则的快照。Agent 读一份规则说明就可以开始转录，多页可以分工。程序批量接收页稿并保留修订历史，最后合并各页、检查格式并生成交付包。

### 选哪套规则

| 我的笔记 | 建议规则 | 可以保留的内容 |
| --- | --- | --- |
| 课堂笔记、习题和证明 | [学习 `study`](rules/study/GUIDE.md) | 14 个模块，含题目、解答、命题、证明、插图和表格 |
| 日记、行程、简短会议记录 | [日常 `daily`](rules/daily/GUIDE.md) | 日期、正文、补充。天气、心情、地点等沿用原标签 |
| 希望增加会议决议、实验步骤或自己的排版 | 自定义 | 复刻已有规则，再按需增减模块或修改模板 |

学习规则支持 Markdown 管道表、LaTeX 数学数组、合并单元格的 HTML 表格和静态 Mermaid 流程图。复杂表格可直接裁图。不同阅读器对公式、颜色和流程图的支持有差异，遇到问题可查看[显示与兼容性排查](references/troubleshooting.md)。

### 选哪种审核

三种模式都检查页数、结构、图片和 Markdown，并汇总疑点。**自动检查通过仍可能有抄错的数字、符号或图中标签。**

| 你可以对 Agent 说 | 模式 | 转录后再次对照原稿的范围 |
| --- | --- | --- |
| 「直接转录，疑点留给我看」 | `quick` 默认 | 无强制复核，允许带疑点交付 |
| 「重点检查存疑和裁图的页面」 | `focused` | 有疑点、页级警告或裁图的页 |
| 「逐页核对原稿后再交付」 | `full` | 全部页面，包括空白页 |

## 想调整排版时

Windows 可双击 `Studio.cmd`。其他环境用安装了依赖的 Python 运行 `python scripts/studio.py --open`。工作室在本机浏览器中运行，已包含前端依赖，无需安装 Node.js。

1. 选择内置规则，点击「复刻规则」并起一个新 ID。也可以从空白规则开始。
2. 调整模块、识别提示、标签、颜色或模板。在「JSON」「Markdown」「预览」之间切换，看同一段笔记会如何呈现。
3. 点击「保存规则」。新项目按新 ID 使用，已有项目继续沿用创建时的快照。

内置规则和模块只读。自定义内容默认存放在 `~/.writing-to-md`。建议保留整个项目以便改稿或恢复版本。对外分享前检查裁图、来源文件名及审核说明中是否有私人信息。

## 继续阅读

- [Agent 操作入口](SKILL.md) · [命令行转录、改框、恢复与拆分合并](references/operations.md)
- [自定义规则、JSON 示例与输出文件](references/output-spec.md) · [常见问题](references/troubleshooting.md)
- [回归测试与实际转录评估](references/testing.md) · [许可证](LICENSE)
