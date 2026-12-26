# writing-to-md · 笔记转 Markdown

**把手写笔记、课堂讲义和日记照片转成能搜索、能编辑的 Markdown。** 给能看图的 Agent 一份 PDF、几张照片或一个扫描件目录，它会按原稿顺序转录。你可以在正文里读公式、看插图，在单独的审核报告里查找需要回看原稿的地方。

> **V3.2** · 支持选页转录、跨页续写和疑点校对。需要能读图、读写文件和执行命令的 Agent。识别由你使用的模型完成，安装脚本负责配置本地工具。

只想转录一段推导时，可以直接告诉 Agent「只转录 PDF 第 5 页，先看第 4 页确认衔接」。即使分给不同模型处理，每个模型也会拿到当前页和紧邻的上一页原图。**上一页可能在选页范围外**，仅供判断衔接。可用[等比数列示例](tests/notebooks/README.md#只转录续写页)试一遍。

## 看看转录效果

| 原稿 · 导数的定义 | Markdown 预览 |
| --- | --- |
| [![导数原稿，含双色推导和切线图](tests/notebooks/inputs/A/2.jpg)](tests/notebooks/inputs/A/2.jpg) | [![排版后的导数笔记](tests/notebooks/examples/A2.png)](tests/notebooks/examples/A2.png) |

原稿中，红色箭头从「别把这一项丢了！」指向分子里的 `h²`。转录时，**脚注标号放在完整公式之后**，脚注里写明所指的项和原批注。下面省略了笔色和部分推导，完整结果见 [A2 成稿](tests/notebooks/examples/A2.md)。

```markdown
$$\frac{4h+h^2}{h}$$

[^p2-a1]

[^p2-a1]: $h^2$　别把这一项丢了！
```

指向文字时，标号紧跟原词，如 `**闭区间**[^p1-a1]`。行内公式写成 `$x=2$[^p1-a2]`。没有明确指向的旁批保留在原处。下划线、荧光笔或方框表示的文字强调统一用 `**加粗**`。详见[箭头旁批与脚注](references/output-spec.md#箭头旁批与脚注)。

下面四份成稿由仓库内的参考 JSON 生成。点击原图可以逐项核对。脚注的显示和跳转取决于阅读器，实际读图效果取决于模型和原稿质量。

| 原图 | 可以核对的细节 | 参考稿 | 成稿 |
| --- | --- | --- | --- |
| [A2 导数的定义](tests/notebooks/inputs/A/2.jpg) | 红色项的脚注、切线图的坐标和两道未答练习 | [JSON](tests/notebooks/reference/A/page-002.json) | [Markdown](tests/notebooks/examples/A2.md) · [预览](tests/notebooks/examples/A2.png) |
| [B3 萌发记录](tests/notebooks/inputs/B/9.jpg) | 合并表头，B2 盘被涂掉的数据留空，其他盘的零照录 | [JSON](tests/notebooks/reference/B/page-003.json) | [Markdown](tests/notebooks/examples/B3.md) · [预览](tests/notebooks/examples/B3.png) |
| [C1 借书日记](tests/notebooks/inputs/C/1.jpg) | 正文保留改后的 15:00，原读法 14:00 写入审核报告 | [JSON](tests/notebooks/reference/C/page-001.json) | [Markdown](tests/notebooks/examples/C1.md) · [预览](tests/notebooks/examples/C1.png) |
| [D4 剪辑笔记](tests/notebooks/inputs/D/4.jpg) | 自定义声景规则，双栏时间码、点位和待办 | [JSON](tests/notebooks/reference/D/page-004.json) | [Markdown](tests/notebooks/examples/D4.md) · [预览](tests/notebooks/examples/D4.png) |

[浏览 24 页模拟笔记和 6 页 PDF](tests/notebooks/README.md) · [在本地复现这些结果](references/testing.md#回放模拟笔记)

## 先试一页

把笔记照片和下面这句话一起发给已安装本技能的 Agent。

```text
用 writing-to-md 按「学习」规则转录这张照片。保留原有公式、颜色和插图，看不清的地方记到审核报告。请把完整的交付目录和正文路径给我。
```

从 **`final/README.md`** 打开笔记。`note.md` 是可编辑的正文，`review.md` 列出疑点、警告和已登记目视复核的页码。移动或分享时带上整个 `final/`，避免图片链接失效。

## 安装

在 GitHub 当前分支点击 **Code → Download ZIP**，解压后将包含 `SKILL.md` 的目录改名为 `writing-to-md`，放进 Agent 的技能目录。也可以让 Agent 按下面的说明安装。

```text
请从我提供的 writing-to-md 仓库分支或压缩包安装完整技能，按当前应用的技能发现机制放置目录。用 Python 3.10 或更高版本运行根目录的 install.py，读出 assets/selftest.png 里的编号，并告诉我安装位置、自检结果和后续使用的解释器路径。
```

手动安装时，在技能根目录执行以下命令。Windows、macOS 和 Linux 使用同一个安装器。根据系统配置，可将 `python` 换成 `py -3` 或 `python3`。

```bash
python install.py
```

安装器创建或复用 `.venv`，安装 Pillow 和 PDF 引擎 pypdfium2，然后自动运行自检。**只处理图片**可用 `python install.py --images-only`。以后要读 PDF，再运行一次完整安装即可。

后文和操作手册中的 `python` 均指安装成功时打印的解释器。无需激活虚拟环境。

| 系统 | 再次自检 |
| --- | --- |
| Windows | `.\.venv\Scripts\python.exe scripts/doctor.py` |
| macOS / Linux | `.venv/bin/python scripts/doctor.py` |

让 Agent 读出[自检图](assets/selftest.png)中的编号，确认它能看到图片。若应用没有自动发现技能，可把 [SKILL.md](SKILL.md) 的本地路径交给 Agent。使用 uv、离线依赖或已有环境时，参见[安装选项](references/operations.md#安装选项)。

## 从原稿到成稿

```mermaid
flowchart TD
    A["PDF 或图片"] --> C["创建项目并分页"]
    B["内置或自定义规则"] --> C
    C -->|"上一页、当前页和 RULE.md"| D["Agent 只转录当前页"]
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
| 「重点检查疑点、裁图和跨页衔接」 | `focused` | 有疑点、页级警告、裁图或续写标记的页 |
| 「逐页核对原稿后再交付」 | `full` | 全部页面，包括空白页 |

### 自己核对和改字

拿到转录项目后，可以在本机对照原图、放大疑点区域、修订文字并登记复核。把命令中的目录换成实际项目路径。

```bash
python scripts/flow.py review --work "../笔记项目" --open
```

复核页和工作室只做简易预览，显示标题、粗体、引用和普通表格。公式、流程图和复杂表格保留源码。点击「用默认阅读器打开」，即可在自己的 Markdown 应用中查看排版。**在复核页提交修订**，再按[操作手册](references/operations.md#交互校对)重新交付。外部阅读器中的改动不会回写项目。

## 想调整排版时

Windows 可双击 `Studio.cmd`。其他环境用安装了依赖的 Python 运行 `python scripts/studio.py --open`。工作室在本机浏览器中运行，无需安装 Node.js 或额外的预览引擎。

1. 选择内置规则，点击「复刻规则」并起一个新 ID。也可以从空白规则开始。
2. 调整模块、识别提示、标签、颜色或模板。在「JSON」「Markdown」「简易预览」之间切换，看同一段笔记会如何呈现。
3. 点击「保存规则」。新项目按新 ID 使用，已有项目继续沿用创建时的快照。

内置规则和模块只读。自定义内容默认存放在 `~/.writing-to-md`。建议保留整个项目以便改稿或恢复版本。对外分享前检查裁图、来源文件名及审核说明中是否有私人信息。

## 继续阅读

- [Agent 操作入口](SKILL.md) · [命令行转录、改框、恢复与拆分合并](references/operations.md)
- [自定义规则、JSON 示例与输出文件](references/output-spec.md) · [常见问题](references/troubleshooting.md)
- [回归测试与实际转录评估](references/testing.md) · [许可证](LICENSE)
