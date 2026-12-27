# writing-to-md · 手写笔记转 Markdown

把笔记照片、扫描件或 PDF 交给 AI Agent，转成**可搜索、可编辑的 Markdown 笔记**。

保留原稿中的笔色、表格和手绘图，数学公式转为 LaTeX。有明确指向的旁批转为脚注，标号放在公式外。模糊字迹和涂改记录单独列入校对报告。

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

## 快速使用

1. 在[最新发布页](https://github.com/Yangyuwuhan/writing-to-md/releases/latest)下载 `writing-to-md-版本号.zip`，解压后把 `writing-to-md` 文件夹放进 Agent 的技能目录。
2. 在该目录用 Python 3.10 或更高版本运行 `python install.py`。只转图片可用 `python install.py --images-only`。
3. 把原稿交给能读图、读写文件并执行命令的 Agent，告诉它你需要哪些页。

> 用 writing-to-md 把这份课堂笔记的第 2 至 6 页转成 Markdown，保留笔色和插图，重点核对跨页推导。看不清的地方标出来。

用喜欢的 Markdown 阅读器打开同名笔记，例如 `高数课堂笔记/高数课堂笔记.md`。移动或分享时带上整个笔记文件夹，插图都在 `figures/` 里。

## 简单架构

- **Agent 读图** · 依据学习、日常或自定义规则逐页转录。长笔记可分给多个子代理，每组都能看到起始页的上一页。
- **本地脚本排版** · Python 校验页稿、裁图并生成 Markdown。多代理协作时，可把交接处的两页并排核对。
- **项目与成稿分开保存** · 默认只交付正文和 `figures/`，可按需保留逐页 JSON。疑点见 `work/review.md`。

[使用手册](references/operations.md) · [自定义规则](references/output-spec.md) · [常见问题](references/troubleshooting.md) · [测试样例](tests/notebooks/README.md) · [版本记录](CHANGELOG.md) · [许可证](LICENSE)
