# 转录、复核与版本操作

从 Skill 根目录运行命令。把 `python` 换成[安装时使用的解释器](#安装选项)，把 `../原稿` 和 `../笔记项目` 换成实际路径。以下例子中的页码、版本和裁框都需要按项目替换。

## 安装选项

用 Python 3.10+ 运行 `python install.py`。安装器在技能目录中创建或复用 `.venv`，安装 [requirements.txt](../requirements.txt) 中的 Pillow 和 pypdfium2，并自检图片与 PDF 支持。后续命令用安装完成时打印的 Python 路径。

- 默认使用虚拟环境中的 pip，也可加 `--uv` 使用已安装的 `uv pip`。如果系统 Python 缺少 `ensurepip`，安装器会自动选用可用的 uv。在 Ubuntu 上也可以为当前 Python 安装对应的 `python3-venv` 软件包。
- 离线安装前，在与目标环境的操作系统、架构和 Python 版本匹配的联网机器上运行 `python -m pip download --only-binary=:all: -r requirements.txt -d vendor/wheels`。将这个目录复制到目标技能目录下。只要 `vendor/wheels/` 存在，安装器就只从其中查找依赖。
- 已有独立环境时，可直接使用该解释器运行 `python -m pip install -r requirements.txt` 和 `python scripts/doctor.py`。

## 新建项目

```bash
python scripts/flow.py start --input "../原稿" --work "../笔记项目" --rule study
```

- `--input` 接受 PDF、PNG、JPG/JPEG、WEBP、TIF/TIFF、BMP 或目录。目录只读顶层，文件名按数字自然排序，例如 `2.png` 在 `10.png` 之前。PDF 和多帧图片按页或帧展开。检查返回的页数及 `warnings`，尤其注意被忽略的文件和近空白页。
- `--work` 指向新目录或空目录。原件副本放入 `work/input/`，页图放入 `work/pages/`。工作目录不要和原稿或 Skill 目录混用。后续命令始终传项目根目录，不要传其下的 `work/`。
- 按需替换 `--rule study` 或加 `--review-mode focused`、`--review-mode full`。创建时会保存规则和模块快照。后续改用户库不会改变该项目。
- 长笔记建议加 `--compact`，先看页数和警告，省去整本的逐页任务清单。分工后由各代理用 `context --pages` 获取自己负责的页。
- 大 PDF 不想保留额外副本时，给 `start` 加 `--reference`。两种模式都保留实际使用的 PNG，包括选区外的上一页。引用模式下，外部原件移动或变化时 `status` 的 `source_warnings` 会提示，仍可用导入时的页图继续工作。
- 需要记录每次提交和运行耗时时，给 `start` 加 `--debug`。默认只保留当前稿、修订历史和必要的复核记录。

## 选页与跨页衔接

`start --pages` 使用原稿页号，目录内所有文件按自然顺序连续计页，从 1 开始。选页自动去重并按原稿顺序排列。后续命令都用从 1 重新编号的**项目页号**。

选页时只生成所选页及其上一页的页图。默认的 `work/input/` 仍保留涉及的完整源文件，例如整份 PDF。分享转录结果时只发送 `finish` 返回的 `output` 文件夹。

```bash
python scripts/flow.py start --input "../课堂.pdf" --work "../课堂选页" --pages "2-3,5"
python scripts/flow.py context --work "../课堂选页" --pages "1-3"
```

| 项目页 | 本次新打开的原稿页 | 只写当前页 |
| --- | --- | --- |
| 1 | 1、2 | `work/incoming/page-001.json` |
| 2 | 3（原稿第 2 页仍在上文中） | `work/incoming/page-002.json` |
| 3 | 4、5 | `work/incoming/page-003.json` |

上表假设同一代理按顺序完成三页。`start` 默认返回全部任务，已有 `page_list` 可直接使用。`context` 用于单独取回任务，例如只接手项目第 2 页时传 `--pages "2"`，此时需先看原稿第 2 页，再转录原稿第 3 页。

每个代理先读 `rule_document`，按 `page_list` 中的 `images` 顺序看图。任务开头或原稿跳页后，先看紧邻的上一张原稿（如有），即使它不在选区内。同一任务连续读图时复用上页，若上下文压缩后看不到它，或衔接难辨，就用 `previous_image` 回看。上一页只读，只将当前页写入 `output_file`。

确认上页未写完时，在当前页首块加 `"continuation":true`。保留原稿已有标签，衔接不清用 `doubt` 记录。见[页稿格式](output-spec.md#续写和疑点定位)。

## 连续分页与边界复核

普通笔记约 10 页可由主代理连续转录。待转录内容能分成多组且宿主支持并行时，再安排子代理。以下示例用 5 个并发名额，每组目标 10 页。

```bash
python scripts/flow.py plan --work "../笔记项目" --workers 5 --target-pages 10 --compact
```

`--workers` 是并发上限。`--target-pages` 默认 10，推导密集时可调小，文字稀疏时可调大。规划器把每段连续待写的项目页均分为接近目标大小的组。例如默认目标下 15 页仍为一组，16 页分两组各 8 页，100 页分 10 组。上例中 100 页分两轮完成，结果中的 `target_pages` 和 `rounds` 分别为 10 和 2。

1. 主代理可先加 `--dry-run` 预览。正式规划只在 `work/project.json` 写入分工边界。按 `assignments` 中的 `round` 逐轮分派，子代理由宿主调度。
2. 精简结果中每项只有 `round`、`worker` 和页码字符串 `pages`。把项目根目录和页码范围交给对应代理。例如第 2 组执行 `python scripts/flow.py context --work "../笔记项目" --pages "11-20"`，先看第 10 页，只写第 11 至 20 页。若未加 `--compact`，`pages` 是页号数组，直接分发含规则路径和逐页任务的完整条目即可。
3. 子代理各自写稿，主代理统一提交。不支持子代理时，主代理可按组顺序处理。中断后先核实上一轮已停止，用 `status` 检查退回或损坏的稿件。重新规划会跳过已有规范页 `saved` 和待提交页 `incoming`。
4. `boundaries` 只连接相邻的原稿页。分组中途接手的页与已有稿件之间也需要核对。若跳选原稿 3、5 页，第 5 页看第 4 页原图，两份转录稿之间不建边界。

```bash
python scripts/flow.py review --work "../笔记项目" --boundaries --open
```

两侧提交后可用此命令只打开分工交接处，省略 `--open` 生成静态对照。核对上一页末尾和下一页开头是否重抄、漏抄、漏标续写，确认题号、标签、公式和符号。按实际查看的页面逐页登记。每条边界两侧都登记后才完成该对复核，一侧的页稿或原图变动会使两侧登记失效。即使遗漏 `continuation`，重点和完整模式仍会要求核对。快速模式可主动查看。

## 提交和续做

首次提交已经写好的页数组，然后检查进度。

```bash
python scripts/flow.py batch --work "../笔记项目"
python scripts/flow.py status --work "../笔记项目"
```

`batch` 默认扫描 `work/incoming/` 下的 `page-NNN.json`，接收成功且文件未被改动时移除临时稿。退回或尚未提交的文件会保留。用 `--dir` 可提交外部页数组目录，程序保留外部原稿。某一页失败不撤销同批其他成功页，先看 `submitted` 和 `failed`。若出现 `review_error`，先核实哪些页已经接收，再单独生成复核材料。

| 状态字段 | 如何处理 |
| --- | --- |
| `completed`、`pending`、`issues` | 顶层 `pending` 是未通过当前页检查的页。结合 `issues` 区分缺稿、缺图和无效稿件 |
| `incoming` | 本地尚未接收的页数组，先修订或提交，再交付 |
| `boundaries`、`pending_boundaries` | 已记录的交接页对和仍未完成两侧复核的页对。快速模式仅供参考 |
| `continuations` | 首块标记为续写的项目页号 |
| `ready` | 为真表示当前页级检查已通过且没有待提交页稿。最终格式检查和目视复核要求由 `finish` 确认 |
| `visual_review.pending` | 当前模式下还需要目视复核并登记的页 |
| `visual_review.unreviewed` | 所有未登记页。快速审核下非空也可以交付 |

按场景选择一条命令。只想修复首次退回的第 2、5 至 7 页时，改好页数组后执行第一条。要替换已接收的第 4 页时才用第二条。

```bash
python scripts/flow.py batch --work "../笔记项目" --pages "2,5-7"
python scripts/flow.py batch --work "../笔记项目" --pages "4" --force
```

也可用 `python scripts/flow.py page --work "../笔记项目" --page 3 --file "../笔记项目/work/incoming/page-003.json"` 提交单页。省略 `--file` 时从标准输入读取。已知图表数时，单页可加 `--figures 2 --tables 1`，批量用 `--figures "3=2" --tables "3=1"`。插图按不同裁框计，表格按块计，含流程图和裁切表格。裁切表格不重复计入插图。

## 审核与交付

优先采用用户指定的笔记名，未指定时由 Agent 根据整本内容拟一个短标题，传给 `--title`。标题用于命名文件夹和 Markdown 文件，正文仍从原稿内容开始。

```bash
python scripts/flow.py finish --work "../笔记项目" --title "高数课堂笔记"
```

省略 `--title` 时沿用上次的笔记名。首次交付时，脚本依次尝试页稿中的首个标题、原文件名或输入目录名，最后用 `手写笔记-年月日`。脚本会处理文件名中的特殊字符和重名，实际名称以返回路径为准。

`finish` 从 `work/transcripts/` 生成临时交付包和裁图，检查后发布。只要 `work/incoming/` 还有未提交页稿就会暂停交付。

| 模式 | 自动检查通过后，还需核对哪些页 |
| --- | --- |
| `quick` 默认 | 无。疑点和警告仍写入报告 |
| `focused` | 含 `doubt`、页级警告、裁图、续写标记的页及分工边界两侧。成稿检查可能再补充需要复核的页 |
| `full` | 全部页，含空白页 |

可以在 `finish` 临时加 `--review-mode focused` 或 `--review-mode full` 提高等级，不能降级。重试要带上相同的选项，`status` 显示的仍是项目原设定。

重点或完整模式下，若 `batch` 已返回 `review.preview`，可以在交付前打开它，先完成下列复核步骤。若 `finish` 提示待目视复核，打开更新后的 `work/.cache/checks/visual-review.html`，对照原页、文字、裁框和版本差异。需要重新生成指定页对照时可用以下命令。

```bash
python scripts/flow.py review --work "../笔记项目" --pages "2,4"
```

确认真实看过当前版本的第 2、4 页后，才登记这两页，再次运行原来的 `finish` 命令。

```bash
python scripts/flow.py review --work "../笔记项目" --checked "2,4"
```

快速模式也可用 `batch --review` 为本批成功提交的页生成对照，审核等级不变。重交、改框、恢复版本或更改当前页图、上一页图、规则快照后，原登记会失效。新面板只显示本次选页，未受影响页的登记会保留。

本次返回 `released: true` 后，向用户提供**最终笔记、审核网页和项目工作台**三个入口，另附文字审核报告。网页从[项目工作台](#项目工作台)取得，笔记和报告以 `finish` 返回的实际路径为准。

| 返回字段 | 示例路径 | 用途 |
| --- | --- | --- |
| `output` | `高数课堂笔记/` | 移动或分享时带上整个文件夹，包含 `figures/` |
| `deliverable` | `高数课堂笔记/高数课堂笔记.md` | 阅读正文 |
| `review` | `work/review.md` | 查看交付说明、正文链接、审核结果和疑点 |
| `manifest` | `work/manifest.json` | 核对来源、页码、文件和复核记录 |

### 项目工作台

工作台的默认入口是 [http://127.0.0.1:18642/](http://127.0.0.1:18642/)。未打开项目时显示「规则与模块」。打开项目后，同一入口显示「项目概览」，顶部可切换到「审核与校对」和「规则与模块」。

右上角的主题图标依次切换「跟随系统」「深色」「浅色」。浏览器记住手动选择，同一地址下的工作台标签页同步切换。离线审核快照始终跟随系统。主题只影响网页显示，原图和导出的 Markdown 保留原有笔色。

在项目所在电脑运行 `finish` 返回的 `workspace_command` 参数数组。Agent 可在后台启动该命令，读取标准输出的第一行 JSON。若建项目时指定了 `--library`，启动工作台时也传入同一个库。在 Windows 上，把包含 `work/` 的项目根目录拖到 `Studio.cmd` 上即可打开。也可以运行下列命令。

```bash
python scripts/studio.py --work "../笔记项目" --open
```

| 启动结果 | 页面 | 用途 |
| --- | --- | --- |
| `workspace_url` | 工作台固定入口 | 查看当前项目的转录进度、审核情况和成稿 |
| `review_url` | 本项目的审核页 | 对照原稿、解决疑点和登记复核。快速模式也可打开 |
| `rules_url` | 本项目的规则页 | 管理[用户规则库](output-spec.md#工作台)，当前项目仍使用原规则快照 |

再次打开项目会复用本机服务。切换到另一份笔记后，刷新固定入口即可查看新项目。已打开的审核链接仍指向原项目，改字只会写入原项目。

交付时提供实际可用的 `review_url` 和 `workspace_url`，保持工作台运行。服务由首次启动它的终端维持，后续窗口可以关闭。在首次启动的终端中按 Ctrl+C 可停止服务。重启后使用新返回的项目链接。若宿主无法保持服务运行，提供重开命令。网址仅供本机访问，分享笔记只需发送 `output` 文件夹。

### 保留逐页 JSON

给 `finish` 加 `--keep-json`，笔记文件夹内会多出 `json/page-001.json` 等页稿。这些是本次交付使用的[页数组](output-spec.md#agent-提交的页稿)。新提交的页稿保留原始文件内容和排版。网页改字或改框后导出最新校订的数组。旧项目若未保留原始排版，会按当前内容重新生成 JSON。文件可能带有疑点、原读法和裁框。分享前先检查内容。

用相同的原稿、选页顺序和规则新建项目后，可直接复用这些页稿。下例假设已用 `start` 建好 `../重排项目`。

```bash
python scripts/flow.py batch --work "../重排项目" --dir "../笔记项目/高数课堂笔记/json"
```

### 重新交付

更新页稿后，重新运行 `finish` 才会生成新成稿。**每次需要逐页 JSON 都要加 `--keep-json`**。交付失败时，旧目录仍可能存在，请检查本次的 `released`。

- **保留旧目录**　加 `--new-copy` 另存一份。可用 `--title` 取新名字，同名时从 `高数课堂笔记 (2)/` 开始编号，正文文件与新文件夹同名。
- **替换旧版**　加 `--force`，旧版备份到 `work/backups/final-时间戳/`。若在项目流程外改过成稿，先核对改动。只有明确允许覆盖这些改动时才用 `--force --overwrite-edits`。

## 交互校对

`work/.cache/checks/visual-review.html` 是只读快照。需要亲自改字、登记或使用系统阅读器时，在项目所在电脑运行下列命令。可加 `--pages "2,4"` 限定项目页。

```bash
python scripts/flow.py review --work "../笔记项目" --open
```

`--open` 与 `--serve` 都会启动或复用[工作台服务](#项目工作台)。前者自动打开浏览器，后者打印审核链接供手动打开。加 `--pages` 或 `--boundaries` 时，校对范围仅限所选页或交接页，固定入口的项目概览保持不变。

1. 展开上一页核对衔接，点击原图放大。有 `doubt_box` 的疑点会显示框选范围和局部图。简易预览支持标题、粗体、引用和普通表格，公式、流程图及复杂表格保留源码。
2. 点击「用默认阅读器打开」查看选页汇总 `work/.cache/draft/review-pages.md`。这是临时副本，外部编辑不会写回项目。
3. 对照原稿，在疑点处保存改字或保留原文，解决该项。空正文要先补字。含子块或裁图的疑点如需修改，按[提交和续做](#提交和续做)重交该页。看不清时可以保留疑点。
4. 每次解决疑点都会保存新版本。重新核对后点击「确认本页已核对」。面板不会回写 `work/incoming/`，继续修订请从当前规范页的 `blocks` 开始。
5. 执行 `finish` 生成笔记文件夹。已有成稿时按[重新交付](#重新交付)操作。

## 改框与恢复

**改框**　先生成目标页的对照，按框号调整。坐标依次是左、上、右、下，按整页宽高归一化到 0–1000。可重复传入 `--box`。同一页复用相同坐标的裁图会一起调整。

```bash
python scripts/flow.py reframe --work "../笔记项目" --page 4 --box "1=90,230,870,640" --force
```

**恢复**　先查版本列表，再把需要的版本恢复为新版本。以下示例恢复第 4 页的第 1 版。

```bash
python scripts/flow.py history --work "../笔记项目" --page 4
python scripts/flow.py restore --work "../笔记项目" --page 4 --revision 1 --force
```

改框与恢复都会更新当前规范页，**不会回写 `work/incoming/`**。接着改字时，从当前 `work/transcripts/page-004.doc.json` 取出 `blocks` 数组作为新的 `work/incoming/page-004.json`，编辑后只重交该页。不要直接覆盖规范页或把整个规范页对象拿去提交。

首次只保存当前页。修改时，旧稿和版本信息归档到 `work/history/page-NNN/vNNNN.json`。默认重复提交完全相同的页数组文件、置信度也未变化时沿用原版本。需要详细的原始提交和退回记录时，建项目时启用 `--debug`。统计可查 `python scripts/flow.py metrics --work "../笔记项目"`。

## 归档、拆分与合并

输入可以是已交付的项目根目录，也可以是单独复制出来的笔记文件夹。需要一并保留原稿来源、疑点和复核记录时，使用项目根目录。目标目录放在所有输入目录外。下面的例子假设笔记名为「高数课堂笔记」，共 6 页。每一步按上一步返回的 `outputs` 替换输入路径，同名目录可能带数字后缀。

```bash
python scripts/package.py archive "../笔记项目" --into "../资料库"
python scripts/package.py split "../资料库/高数课堂笔记" --part 1-3 "上篇" --part 4-6 "下篇" --into "../资料库"
python scripts/package.py merge "../资料库/上篇" "../资料库/下篇" --title "合订本" --into "../资料库"
```

合并至少需要两份笔记。拆分和合并会重排页码、重写图片路径和脚注引用，并同步已有的疑点和复核范围。原件保留。每份输出的清单和报告单独放在 `--into` 指定目录下的 `work/<笔记名>/`，例如 `../资料库/work/合订本/review.md`。

三个命令默认仅输出正文和 `figures/`。需要逐页 JSON 时，每一步都加 `--keep-json`。项目可提供与成稿一致的页稿，单独复制的笔记则需带上 `json/`。仅凭 Markdown 无法恢复原页数组。

`python scripts/cleanup.py --work "../笔记项目"` 默认只预演。加 `--apply` 会校验交付包、当前源稿与待提交文件，仅清除 `work/.cache/` 内已知的预览和检查产物。页图、规范页、复核登记、版本、原稿副本和旧交付包保留。先关闭交互校对，另存需要的预览文件。清理后要新登记复核，请重新生成对照。
