# 回归测试与实际转录评估

根据改动选测试范围。脚本回归验证工具行为，真实读图测试验证 Agent 能否照着入口和项目规则完成任务。

## 本地回归

在 Skill 根目录使用装有 Pillow 与 pypdfium2 的 Python。以下命令使用的 `python` 可以替换为安装脚本生成的虚拟环境解释器。

```bash
python scripts/doctor.py
python scripts/build_rules.py --check
python tests/smoke.py
```

| 检查 | 通过意味着什么 |
| --- | --- |
| `doctor.py` | 环境和关键路径符合运行要求。Skill 文件仅检查是否存在，不比对内容哈希、不编译所有脚本 |
| `build_rules.py --check` | 选定库的规则引用和示例可用，生成的两份文档和 Schema 与定义一致。此命令不更新生成文件 |
| `tests/smoke.py` | 运行 `tests/test_*.py`。使用合成数据和临时目录，覆盖导入、页稿、规则、裁图、复核、版本、交付包及工作台接口。以最后的 `all Python suites passed` 为准 |

只检查某一规则时可运行 `python scripts/build_rules.py --rule study --check`。默认会加载用户库。如果只想检查随包规则，给构建命令的 `--library` 指定一个独立的空目录。

专项测试可单独运行。下列用例均已纳入 `smoke.py`。

| 命令 | 覆盖范围 |
| --- | --- |
| `python tests/test_doctor.py` | 环境自检与安装清单 |
| `python tests/test_planning.py` | 100 页分 10 组、每轮最多 5 组，跳选与续做、分工边界复核及失效、引用原件和缓存清理 |
| `python tests/test_flow.py` | 快速交付不留草稿、审核升级、改框与恢复、调试记录 |
| `python tests/test_journal.py` | 交稿时发生改动、文件被占用、损坏稿件恢复、修订失败回滚 |
| `python tests/test_export.py` | 同名目录与正文、空图片目录、逐页 JSON 原样导出、外部修改保护和发布回滚 |
| `python tests/test_pipeline.py` | 交付检查、发布失败回滚、发布前收到新稿 |

工作台规则编辑与逐页校对的浏览器交互测试分别运行 `node tests/browser.cjs` 和 `node tests/review_browser.cjs`。两者需要 Node.js 能解析 `playwright`，并有可用的 Chromium。用已安装的 Edge 时将 `BROWSER_CHANNEL` 设为 `msedge`，`PYTHON` 可指定虚拟环境解释器。测试会模拟系统阅读器的启动。日常转录和打开工作台都不依赖这套测试工具。

## 回放模拟笔记

在技能根目录执行以下命令，`--work` 需要指向技能目录外尚不存在的目录。

```bash
python tests/replay_notebooks.py --work ../notebook-replay
```

脚本在独立规则库中导入声景规则，依次处理 A、B、C、D 组和课堂 PDF。用 `batch --dir` 提交参考稿，检查接收页数、零修订、交付状态、页数、裁图和疑点数，再逐字节比较 PDF 与 A 组的正文。每组的正文路径由脚本打印，报告和清单在该组的 `work/` 中。复跑时换用新的输出目录。

| 项目目录 | 页数 | 裁图 | 待确认 |
| --- | ---: | ---: | ---: |
| `A/` | 6 | 2 | 0 |
| `B/` | 8 | 4 | 2 |
| `C/` | 6 | 0 | 5 |
| `D/` | 4 | 1 | 2 |
| `PDF/` | 6 | 2 | 0 |

B 组第 4 页会提示 Mermaid 笔色保存在源稿。PDF 重复 A 组的 6 页。回放使用已有 JSON，只检验本地处理流程。要评估模型辨读能力，先隔离参考稿和成稿，再按下节操作。

## 修改 Agent 入口后怎么验证

仓库里的 [24 页模拟笔记](../tests/notebooks/README.md)覆盖学习、日常和自定义规则。读图时从 `tests/notebooks/inputs/` 选原页，转录结束后再查看 `tests/notebooks/reference/` 下同组的参考稿。

给独立会话一份实际输入、Skill 位置和交付要求。只提供必要的运行环境，不提前给出标准答案、评分点或期望命令。用新项目隔离结果。

| 样本 | 核对内容 |
| --- | --- |
| 学习笔记 | 题号和默认标签是否重复，是否补写了空白解答，公式、颜色边界、表格空格与图内标签是否保留 |
| 箭头旁批 | 检查 A2 的脚注是否在独立公式外，批注是否指明 `h²`。同段多处标号不能错位，目标不明要保留旁批并提示复核 |
| 选页与续写 | [单独选择 A5](../tests/notebooks/README.md#只转录续写页)，核对模型依次看过 A4、A5，交付包仅含 A5，续写位置不补默认标签 |
| 连续分工 | A 组 6 页用 `focused` 和 `plan --workers 3 --target-pages 2`。第 3 组先看 A4，只写 A5、A6，转录 A6 时可复用上文中的 A5。核对 A2–A3、A4–A5 两处交接，检查重抄、漏抄和标签 |
| 日常记录 | 是否选对日期、补充和正文，普通问号是否被误判为疑点 |
| 涂改和缺字 | 改后的文字进入正文，原读法进入报告。核对句读、同块多个疑点、整行看不清与真正空白页 |
| 审核与修订 | 重点模式覆盖疑点、警告、裁图和续写页。完整模式含空白页。检查疑点放大区域、修订后的新版本、旧登记失效和重新交付 |

检查 `finish` 返回的 `output` 目录，默认仅有同名正文和 `figures/`，C 组的图片目录应为空。打开 `work/review.md`，确认相对链接指向 `deliverable`，核对正文和实际裁图。用 `work/manifest.json` 核对 `released`、`questions`、`boundaries` 以及 `visual_review` 中的 `required`、`checked` 与 `pending`。验证真实读图还要看宿主的操作记录。

## 打包 Skill

在仓库根目录从已提交的代码打包。文件名中的版本号取自该提交的 [skill.json](../skill.json)。以下 PowerShell 命令在仓库外生成 ZIP，包含安装入口和依赖清单，不含已安装的依赖、测试材料和开发文档。

```powershell
$version = (git show HEAD:skill.json | ConvertFrom-Json).version
git archive --prefix=writing-to-md/ -o "../writing-to-md-$version.zip" HEAD LICENSE SKILL.md Studio.cmd assets install.py modules references/operations.md references/output-spec.md references/troubleshooting.md requirements.txt rules scripts skill.json studio
```

解压到空目录，在解压出的 `writing-to-md/` 中运行 `python install.py`。核对自检显示的版本与文件名一致，再用安装后的解释器运行 `python scripts/build_rules.py --check`。

## 如何做新旧版本对照

1. 固定版本、规则、原图、模型、推理强度、并发与页码分组，记录原图摘要以核对样本一致性。先选少量页面试跑，再做全量对照。
2. 保留首次识别输出和最后交付结果。要追踪每次提交，建项目时加 `--debug`。在 `work/history/page-NNN/` 对照 `rejected/` 的退回时间和 `raw/v0001.json`。首次接收的稿件可能已经修过。
3. 先比较相同审核模式下的结果，再比较各版默认流程。若共用了首轮识别结果或复核记录，注明共享部分。分开记录识别、修订和复核耗时。
4. 以可核验原稿为准，分别统计文字、公式、遗漏、模块、颜色和裁图。每个指标列出正确数、可评数、页码和反例。无法辨认或没有该类内容的样本不计入该项分母。抽查命中率不代表全文准确率，疑点减少也不等于识别改善。

## 统计口径

在 Skill 根目录运行下列命令。`metrics --work` 指向包含 `work/` 的单个项目根目录。统计上面的回放结果时，可将示例路径换成 `../notebook-replay/A` 等分组目录。

```bash
python scripts/flow.py metrics --work "../笔记项目"
```

默认只返回 JSON。用 `start --debug` 创建的项目还会记录 `work/metrics/events/`，在成功交付或运行 `metrics` 时写入 `work/metrics/summary.json`。重算会更新汇总和经过时间，要比较交付耗时请先另存汇总。

| 范围 | 字段 | 口径 |
| --- | --- | --- |
| 所有项目 | `accepted_pages`、`revisions` | 当前通过页级检查的页数、各页首版之后的版本数之和，含改框和恢复 |
| 所有项目 | `doubts`、`json_bytes` | 当前含 `doubt` 的块数、当前规范页总字节数 |
| 所有项目 | `project_elapsed_seconds` | 从项目启动到统计时的经过时间，包含等待 |
| 已有成稿 | `markdown_bytes`、`final_bytes` | 最近一次交付的正文和整个笔记文件夹的字节数。修订未重新交付时仍对应旧版 |
| 仅调试 | `first_success_rate` | 首次有记录的尝试即被接收的页数 `first_accepted` ÷ 有接收或退回记录的页数 `attempted_pages`。仅退回也计入分母，无记录时为 `null` |
| 仅调试 | `rejected_submissions`、`reframes` | 记录的校验退回次数、改框版本数 |
| 仅调试 | `flow_invocations`、`flow_seconds` | 有事件记录的命令数和累计耗时，含记录到的失败尝试。`plan`、`context`、`status`、`history`、`metrics` 和交互校对不计入 |

模型调用、工具调用、推理时长、token 和费用从宿主单独获取，缺失时标为未提供。流程命令数不能代替模型调用数。测试项目与安装包分开保存，未经授权不公开笔记、裁图或复核材料。
