# writing-to-md · 写页实验版

从手写扫描件得到能随文件夹一起移动的 Markdown 笔记。识别阶段保留原文与结构，出稿阶段按一份项目规则统一排版。改颜色、表格或题解样式后可以复用已有逐页源稿。

## 试用 JSON 转录

新项目每页只需一个数组，例如 `["已知条件",{"solution":"$x=2$","ink":"red"}]`。普通段落直接写字符串。学术预设自动显示「解」，有特殊标签时才填写。普通笔色省略，彩色块内用 `【default:原文】` 恢复普通笔色。脚本保存页码、检查结构并统一排版，读者收到 Markdown 和图片。旧项目沿用原格式。

打开工作室，切到 JSON 页，导入或粘贴数组，再切换学术、简洁和彩笔，比较同一段内容。试排时图片只显示占位符。模型在启动时获取当前规则启用的键，遇到特殊结构才查对应示例。详见 [JSON 页与按需加载](references/json.md)。

## 两分钟试用

有 Python 3.10 或更高版本即可启动工作室。Windows 可双击 `Studio.cmd`，也可以从本目录运行下列命令。

```sh
python scripts/studio.py --open
```

在浏览器选择「学术」查看题解和公式，切换「办公」查看会议与行动项。尝试编辑示例、切换阅读和 Markdown、下载样稿，用惯用阅读器复查。用完在终端按 Ctrl+C。端口冲突时加 `--port 0`。

工作室通过本机回环地址调用与出稿相同的 Python 渲染器。目录内附 Marked、DOMPurify、KaTeX、Mermaid 及其许可证，运行时无需联网、Node 或额外安装前端依赖。浏览器提供近似预览，字号仅影响预览，最终显示由阅读器决定。直接打开 HTML 文件不会启动渲染器。

工作室左栏可独立设置[表格](references/handbook.md#表格选择)和[颜色](references/handbook.md#颜色和阅读器)。表格可直接使用管道表、静态 Mermaid、LaTeX array、合并 HTML 表或原图坐标。颜色支持默认着色、仅保留标记、公式单独着色和不保留标记。流程图预览按需加载本地 Mermaid 13.0.0。

## 安装

仅编辑或预览规则无需安装 Python 包。扫描件转录需要能看图的 Agent，脚本负责导入、排版、检查和交付。把本目录作为 `writing-to-md` 放入宿主技能目录，确保 `SKILL.md` 在该目录第一层。

| 平台 | 安装图片和 PDF 支持 | 仅图片 | 后续使用的解释器 |
|---|---|---|---|
| Windows PowerShell | `.\install.ps1` | `.\install.ps1 -ImagesOnly` | `.\.venv\Scripts\python.exe` |
| macOS / Linux | `bash install.sh` | `bash install.sh --images-only` | `.venv/bin/python` |

图片使用 Pillow，PDF 另需 pypdfium2。也可在自己的虚拟环境中运行 `python -m pip install -r requirements.txt`。用同一解释器执行 `python scripts/doctor.py`。不要把扫描件和工作项目放进技能安装目录。

## 按任务查阅

| 想做的事 | 从这里开始 |
|---|---|
| 转录一份笔记 | [四步流程](SKILL.md#转录流程) → [识别与存疑](references/prompts/recognize.md) |
| 查阅全部内置模块、示例与预设 | [模块与规则手册](references/handbook.md) |
| 选择场景，修改或新建规则 | [工作室与命令行](references/styles.md) |
| 记录表格、颜色、公式和题解 | [JSON 示例](references/json.md) · [旧版源稿](references/modules.md) → [交付格式](references/output-spec.md) |
| 裁图、重新组装、拆分或归档 | [操作手册](references/operations.md) |
| 处理错误或验证改动 | [排查](references/troubleshooting.md) · [开发与测试](references/testing.md) |

可以直接对 Agent 说「用办公规则，启用摘录，把决议改成引用，添加一个沿用注意样式的风险模块。先给我样稿，再把规则另存为周会.json」。具体样式和示例独立于原文，项目规则随时可以导出。

[许可证](LICENSE) · [前端组件及各自许可证](studio/deps/)
