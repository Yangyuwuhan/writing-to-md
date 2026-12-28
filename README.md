# writing-to-md · 手写笔记转 Markdown

把笔记照片、扫描件或 PDF 交给 AI Agent，转成**可搜索、可编辑的 Markdown 笔记**。

## 快速安装

复制下面的提示词，发给能读图、读写本地文件和执行命令的 Agent。

```go
请帮我安装 `writing-to-md` Skill:

从 `https://github.com/Yangyuwuhan/writing-to-md/releases/latest` 下载最新发布的 `writing-to-md-<版本号>.zip`，

将解压后的 writing-to-md 文件夹放入你使用的 Skills 目录，在该目录下使用 Python 3.10+ 运行 python install.py。

安装完成后，告诉我安装位置、版本号和自检结果。
```

<details>
<summary>手动安装</summary>

1. 在[最新发布页](https://github.com/Yangyuwuhan/writing-to-md/releases/latest)的 Assets 中下载 `writing-to-md-<版本号>.zip`，将解压后的 `writing-to-md` 文件夹放入 Agent 的技能目录。
2. 在该文件夹中用 Python 3.10 或更高版本运行 `python install.py`，安装依赖并自动自检。

</details>

安装后，把原稿交给 Agent，直接告诉它你要转录哪些页。

> 用 writing-to-md 把这份课堂笔记的第 2 至 6 页转成 Markdown，保留笔色和插图，重点核对跨页推导。看不清的地方标出来。

## 转录效果

左侧是模拟手稿，右侧是参考转录稿在 **Obsidian 阅读视图**中的截图。点击图片可放大。

| 原稿 · 光照时长与萌发记录 | Obsidian 预览 |
|:---:|:---:|
| [![光照时长与萌发记录原稿](tests/notebooks/inputs/B/9.jpg)](tests/notebooks/inputs/B/9.jpg) | [![萌发数据与合并表头](tests/notebooks/examples/B3.png)](tests/notebooks/examples/B3.png) |

<details>
<summary>导数的定义</summary>

| 原稿 · 导数的定义 | Obsidian 预览 |
|:---:|:---:|
| [![导数推导和切线图原稿](tests/notebooks/inputs/A/2.jpg)](tests/notebooks/inputs/A/2.jpg) | [![导数的定义，含双色公式、切线图与脚注](tests/notebooks/examples/A2.png)](tests/notebooks/examples/A2.png) |

</details>

<details>
<summary>借书日记</summary>

| 原稿 · 借书日记 | Obsidian 预览 |
|:---:|:---:|
| [![借书日记原稿](tests/notebooks/inputs/C/1.jpg)](tests/notebooks/inputs/C/1.jpg) | [![借书日记与改写后的取书时间](tests/notebooks/examples/C1.png)](tests/notebooks/examples/C1.png) |

</details>

<details>
<summary>双栏剪辑笔记</summary>

| 原稿 · 双栏剪辑笔记 | Obsidian 预览 |
|:---:|:---:|
| [![双栏剪辑笔记原稿](tests/notebooks/inputs/D/4.jpg)](tests/notebooks/inputs/D/4.jpg) | [![按点位整理的剪辑笔记](tests/notebooks/examples/D4.png)](tests/notebooks/examples/D4.png) |

</details>

## 主要功能

| 功能 | 能做什么 |
| --- | --- |
| 还原原稿 | 保留措辞、笔色和文字强调。公式转为 LaTeX，有明确指向的旁批转为脚注，标号放在公式外 |
| 处理图表 | 支持普通表格、合并表头和 Mermaid 流程图。手绘图和难以还原的表格可从原稿裁取 |
| 转录长笔记 | 支持多页 PDF、图片文件夹、选页和断点续做。可由多个子代理分段转录，交接处可并排核对 |
| 校对与修订 | 支持快速、重点、完整三种审核模式。可对照原稿改字、查看涂改记录、恢复历史版本 |
| 自定义格式 | 内置「学习」「日常」两套规则，也能让 Agent 按你的习惯创建模块和规则 |
| 整理成稿 | 可按页拆分笔记，也可合并多份笔记，自动更新插图路径和脚注编号 |

### 可以这样告诉 Agent

- **日记**　用「日常」规则转录这组照片，保留原来的日期和措辞，把涂改前的读法记在校对报告里。
- **长笔记**　把这份 80 页的讲义按每组约 10 页分给子代理，重点复核交接处，导出时保留逐页 JSON。
- **续做**　继续上次的高数笔记项目，只补还没完成的页。
- **校对**　打开这份笔记的审核网页，我想对照原图改字，再用自己的 Markdown 阅读器看看效果。

## 自定义模块和规则

**模块**决定一类内容怎么识别和排版，例如「题目」或「解答」。**规则**把多个模块组合成一套适用于特定笔记的格式。可以直接请 Agent 帮你创建、修改和复用。

> 请基于「学习」创建「数学错题本」规则，新增「错误原因」模块。仅在原稿明确写出错误原因时使用，标签加粗，正文用 Markdown 引用。先给我看试排效果，确认后保存到我的规则库。

> 将「数学错题本」中「解答」模块的默认标签从「解」改成「解题过程」。只改这套规则，其他规则保持原样。

> 用「数学错题本」规则转录这次的周练。

想自己调整时，让 Agent 打开 **writing-to-md 工作台**，或在 Windows 上双击技能目录下的 [Studio.cmd](Studio.cmd)。未打开项目时，工作台直接显示「规则与模块」。选中模块即可查看它的 Markdown 源码，切换到「全套示例」可以读完整的示例笔记。

选择「复刻规则」或「新建规则」，添加模块、调整识别提示和版式。点击「用默认阅读器打开」查看排版效果。内置「学习」的全套示例附有折纸示意图，下载 ZIP 后解压即可查看图文。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="tests/notebooks/examples/workspace-dark.png">
  <img src="tests/notebooks/examples/workspace.png" alt="未打开项目时的工作台，左侧选择模块，中间调整版式，右侧显示当前模块的 Markdown 源码">
</picture>

内置规则只读。选中自定义规则后，可在「Agent 文档」里直接写转录要求，点「保存规则」后用于新项目。手写文档会保留，想让文档重新跟随模块变化，可点「恢复自动生成」并保存。

自定义规则默认保存在 `~/.writing-to-md`。点击「删除规则」会将规则移至用户库的 `trash/`，已开始的项目和共享模块都保留。[了解规则与模块](references/output-spec.md#创建和复用规则)

## 转录完成后

Agent 会给你三个入口。

| 入口 | 用途 |
| --- | --- |
| **最终产物** | 打开笔记文件夹或同名 Markdown 正文 |
| **审核网页** | 在「审核与校对」中对照原图、检查疑点和裁图、核对跨页衔接。文字报告见 `work/review.md` |
| **工作台** | 从「项目概览」查看当前进度和审核情况，进入「审核与校对」或「规则与模块」 |

工作台启动后，固定入口为 [http://127.0.0.1:18642/](http://127.0.0.1:18642/)。打开项目后，首页显示「项目概览」，可从顶部切换到「审核与校对」或「规则与模块」。

主题默认跟随系统。点击右上角的主题图标，可在「跟随系统」「深色」「浅色」之间循环切换。旁边两个图标分别打开项目仓库和作者的 B 站主页。

网页只在本机运行，关闭服务后可请 Agent 重新打开项目。在 Windows 上，也可以把包含 `work/` 的项目根目录拖到 [Studio.cmd](Studio.cmd) 上重开工作台。

移动或分享笔记时，带上整个成稿文件夹即可。没有插图时也保留 `figures/`，选择保留逐页 JSON 时会多一个 `json/` 文件夹。

```text
高数课堂笔记/
├── 高数课堂笔记.md
└── figures/
    ├── p002-01.png
    └── p004-01.png
```

## 简单架构

- **Agent 读图** · 连续转录时复用上文，跳页、切换代理或上文丢失时补看紧邻的上一张原稿。
- **本地脚本排版** · Python 校验页稿、裁图并生成 Markdown，项目资料与成稿分开保存。
- **工作台校对** · 对照原稿、调整规则。最终笔记可用自己喜欢的 Markdown 阅读器打开。

[使用手册](references/operations.md) · [自定义规则](references/output-spec.md) · [常见问题](references/troubleshooting.md) · [测试样例](tests/notebooks/README.md) · [版本记录](CHANGELOG.md) · [许可证](LICENSE)
