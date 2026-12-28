# 常见问题

从 Skill 根目录运行命令。`python` 使用安装依赖的解释器，`../笔记项目` 换成包含 `work/` 的项目根目录。

## 环境正常，为什么还不能转录

`python scripts/doctor.py --json` 检查 Python、依赖、关键文件路径、写入权限和磁盘空间。`skill_version` 显示已安装的 Skill 版本。先看 `ready` 和各项 `detail`。

| 现象 | 处理 |
| --- | --- |
| 安装时报找不到可用版本 | 检查 Python 版本及网络。若有 `vendor/wheels/`，请确认离线包匹配当前环境，或将这个目录移出技能目录后再联网安装。详见[安装选项](operations.md#安装选项) |
| `pillow` 或 `pdf-engine` 自检失败 | 图片和 PDF 依赖都需要安装。在 Skill 目录重新运行 `python install.py`，后续使用安装器输出的 Python 路径。若自检已通过但 PDF 仍无法导入，检查文件是否加密或损坏 |
| `skill-files` 列出缺失路径 | 补齐对应文件。如果主动移动了关键文件，同步修改 `skill.json` 中的 `required_files`。只改源码、样式或换行符无需重建清单 |
| 自检通过，Agent 却看不到原稿 | 让 Agent 实际读取[自检图](../assets/selftest.png)。本地自检不能验证宿主的读图能力。无法读图时报告受影响页码，别把它们标成空白 |
| `--work must be new or empty` | 已有项目用 `status` 续做。若上一次导入中断，保留现场，修复原因后换新目录重新导入 |
| 页数不符或顺序异常 | 对照 `work/project.json` 的 `pages` 数组。`start --pages` 用原稿连续页号，后续命令用项目页号。用 `context` 重取页图，`images` 中只有最后一张是待转录页。见[选页与跨页衔接](operations.md#选页与跨页衔接) |

## 提交被退回，或修改后正文没变化

先运行 `python scripts/flow.py status --work "../笔记项目"`。结合 `batch` 返回的 `failed` 和错误里的块路径定位。例如 `blocks[1].solution[0]` 指第二个块中解答的第一个子块。页号从 1 开始，数组下标从 0 开始。

- **找不到页数组**　核对 `work/incoming/page-001.json` 这样的文件名、页号和目录。默认提交成功后，未再改动的临时稿会移除。用 `status` 确认该页是否已接收。不要把 `work/transcripts/` 作为 `--dir`。
- **需要块数组、未启用模块**　检查最外层是否为 UTF-8 JSON 数组，去掉 Markdown 围栏或 `blocks` 外壳。按项目内的 `work/rule/RULE.md` 选模块，一个对象只放一个内容键。分类不明确的文字用 `text`。
- **控制字符、公式或笔色未闭合**　JSON 中 LaTeX 反斜线要双写，例如 `"$\\frac{1}{2}$"`。颜色标记可包住完整公式或公式内部的一段，左右边界不能和公式交叉。
- **表格列数不符**　检查完整分隔行、空单元格和每行列数。数学数组的列格式与内容列数应一致。合并格需核对跨行、跨列范围。复杂结构可用表格裁框，见[图表示例](output-spec.md)。
- **箭头目标无法唯一定位**　检查旁批和所指块是否在同一数组中相邻。`target` 不含笔色、星号，数学子式只用一对 `$`。猜不准时保留原批注并写 `doubt`。见[脚注示例](output-spec.md#箭头旁批与脚注)。
- **已有页或重交后内容没变**　用 `history` 确认当前版本。替换已接收的页时，给 `batch` 指定 `--pages` 和 `--force`。检查 `failed`，重交失败会保留上一版。`work/incoming/` 中仍有待提交页稿时，`finish` 会暂停交付。成功[重新交付](operations.md#重新交付)后打开本次返回的 `deliverable`。

## 项目显示 ready，但 finish 没有交付

1. `ready` 表示页级检查已通过且没有待提交页稿。若 `finish` 报 `mdcheck failed`，先看终端里的错误码和提示。需要定位整稿行号时，依次运行 `python scripts/assemble.py --work "../笔记项目"` 和 `python scripts/mdcheck.py --work "../笔记项目"`，对照 `work/.cache/draft/note.md` 与 `work/.cache/checks/mdcheck.json`。修正源数组并重交相应页，避免直接改生成的草稿。
   - `unclosed-fence` 表示代码块没有闭合。检查报错行，使用相同字符、长度不短于开头的独立一行结束代码块。
   - `footnote-in-math` 表示标号落入公式。检查原稿中手写的标号，把它移到整个公式之外。`footnote-missing` 和 `footnote-duplicate` 分别表示脚注缺少定义或定义重名。
   - 若出现「正文图片引用与源稿不符」，检查代码块或自定义模板是否把图藏在代码或注释中。重复引用同一裁图时，每次引用都应在正文中可见。裁图文件校验失败时，先核对原图和源稿，再重新生成交付包。
2. 若提示待目视复核，打开本次生成的 `work/.cache/checks/visual-review.html`。重点审核可能在成稿检查时新增警告页。看过当前版本后按[复核步骤](operations.md#审核与交付)登记，再用相同审核参数重试。
3. 若登记失败或失效，检查当前页图、上一页图、规范页、规则快照或提交版本有无变化。对相应页重新运行 `review --pages` 生成对照，实际核对后再登记。涉及[分工边界](operations.md#连续分页与边界复核)时，先补齐两侧页稿。任一侧修改后都需重新核对两页，可用 `review --boundaries` 查看。
4. 若已有成稿，加 `--new-copy` 保留原目录并另存一份，或加 `--force` 备份后替换。若在外部改过成稿，先核对差异，明确允许覆盖后才用 `--force --overwrite-edits`。需要带上逐页 JSON 时仍要加 `--keep-json`。检查本次返回的 `released`，不要仅凭目录存在判断成功。

`review_error` 表示复核材料生成出了问题。先核实 `submitted` 和当前状态，已接收页无需因此重交。报告中的「未登记」包含当前审核模式不要求复核的页，和「仍需复核」的范围可能不同。

## 复核页无法修改或打开阅读器

直接打开 `work/.cache/checks/visual-review.html` 只能查看快照。用 `python scripts/flow.py review --work "../笔记项目" --open` 打开[交互校对](operations.md#交互校对)，保持首次启动服务的终端运行。若提示版本变化，刷新后重新核对。

「用默认阅读器打开」调用运行 Python 的电脑上关联的 `.md` 应用。若系统没有图形桌面或未设置文件关联，可运行 `python scripts/flow.py review --work "../笔记项目"` 生成静态对照，再自行打开 `work/.cache/draft/review-pages.md`。要保留改字，请在交互校对页提交并重新交付。

## 手机上公式、颜色或插图显示异常

先打开 `finish` 返回的 `deliverable` 查看 Markdown 源码，区分内容缺失和阅读器不支持某种写法。也可从项目的 `work/review.md` 进入正文。

- 如果显示图片路径，确认同级 `figures/` 已随正文复制，文件名和相对位置未改动。
- **折纸示例缺图**　重新选择内置「学习」规则的「插图」或「全套示例」，再用默认阅读器打开。下载后先解压整个 ZIP，保留 `preview.md` 同级的 `figures/`。手填 JSON 和用户规则试排时，裁图坐标只生成图片引用。
- 默认对文字使用 HTML `span`，公式使用 LaTeX `\textcolor`。阅读器可能过滤样式或不支持该命令。可以复刻规则，新项目选 `markers` 保留标记或 `none` 输出无色正文。
- 「规则与模块」显示 Markdown 源码。审核页的简易预览也会保留公式、流程图和复杂表格源码。请用默认阅读器核对排版。若阅读器无法显示某张表，可在允许 `table` 的规则下把该表改为原图裁切。

## 如何重新打开工作台

- 默认入口为 [http://127.0.0.1:18642/](http://127.0.0.1:18642/)。只管理规则时运行 `python scripts/studio.py --open`，打开项目时运行 `python scripts/studio.py --work "../笔记项目" --open`。
- **页面仍显示上一份笔记**　重新访问固定入口，或使用新项目的直达链接。旧审核链接始终对应原来的笔记。
- **后续启动窗口自动关闭**　工作台会复用已有服务。关闭首次启动服务的终端后，所有页面都无法继续操作。重新运行项目启动命令，使用新返回的审核链接。
- **其他程序占用了端口**　工作台会报错。可在上述命令后手动加 `--port 0` 临时使用空闲端口，按终端输出的实际地址访问。

## 工作台与命令行结果不同

- 用 `python scripts/rules.py list` 核对 ID。检查工作台、命令行、构建脚本和 `start` 的 `--library` 或 `WTM_RULE_HOME` 是否指向同一用户库。用户库必须位于 Skill 目录外。
- `python scripts/build_rules.py --check` 会检查规则及生成文件，不写入更新。手动改定义后，按[构建说明](output-spec.md#配置与构建)重新生成文档。已有项目仍使用 `work/rule/` 快照。
- **改了模块，Agent 文档没有变化**　手写文档在重建时会保留。可以继续[编辑文档](output-spec.md#编辑-agent-文档)，或点「恢复自动生成」并保存规则。
- **无法删除规则**　内置规则只读。若规则已在别处修改，请刷新并核对后重试。若规则目录含额外文件或链接，请先核查内容。误删的用户规则可从用户库的 `trash/` [恢复](output-spec.md#删除与恢复规则)。
- 工作台右侧的「JSON」用于编辑试排页数组。「导出规则」得到展开快照。需要迁移可编辑配置时，请一并保留用户库中的规则源定义和引用的自定义模块。
