# 开发与测试

`python tests/test_document.py` 覆盖按规则筛选、模块示例与非法结构。`python tests/test_json_flow.py` 检查提交、重排、裁图与原稿保护。两组都包含在 smoke 中。浏览器测试另检验 JSON 导入、换规则、报错、下载及本地存储。

## 从出错的层开始

| 改动 | 可单独运行的脚本 | 观察内容 |
|---|---|---|
| `scripts/rulebook.py`、`styles.py`、`math_tables.py` | `python tests/test_rules.py` | 继承、停用、色彩、代码、空白表头和公式回退 |
| `assets/modules.json` 的识别提示或例子 | `python tests/test_scenarios.py --scene 办公` | 示例能否渲染、混合语料是否丢失、重复或乱序。省略场景跑全部组合 |
| `scripts/rules.py` | `python tests/test_commands.py` | 补丁、模板、改名、禁用、导出与失败保护 |
| 工作室接口 | `python tests/test_studio.py` | 本地临时项目、预览与 CLI 一致性、错误配置不落盘 |
| 共享文档 | `python tests/test_docs.py` | 相对链接、章节、模块标识、示例补丁和试排 |
| 扫描、裁图 | `python tests/test_ingest_crop.py` | 合成图片、多页 PDF、坐标与路径 |
| 快捷工作流 | `python tests/test_flow.py` | 建项目、录页、空页、续做、失败重试、交付 |
| 单个处理阶段 | `python tests/test_assemble.py`、`python tests/test_mdcheck.py` | 缺页、备份、标记及表格检查 |
| 完整交付、二次整理 | `python tests/test_pipeline.py`、`python tests/test_package.py` | 发布、清理、归档、拆分、合并、溯源 |

前五行只需要 Python 标准库。全量测试使用装好两项依赖的解释器，无需真实笔记、API 或模型。不要开启 Python 的 `-O`，部分测试用到了断言。新增分组后把脚本名加入 `tests/smoke.py` 的 `GROUPS`。

改动受校验的脚本、资源或参考文档后，开发者先检查差异，再按顺序执行以下命令。使用者遇到校验错误时请先核实文件来源。

```sh
python scripts/build_skill_manifest.py
python scripts/build_skill_manifest.py --check
python scripts/doctor.py
python tests/smoke.py
```

## 浏览器交互测试

开发环境能加载 Playwright 且备有 Chromium 时运行 `node tests/browser.cjs`。可设置环境变量 `BROWSER_CHANNEL=msedge` 使用已安装的 Edge，或用 `PYTHON` 指定解释器。它在临时项目测试数学预览、新建模块、模板编辑、导出、应用、刷新和多种窗口宽度。此项独立于冒烟测试，正常使用工作室无需安装这些工具。

## 判断效果

1. **规则回归**。冻结逐页源稿和规则，检查标签、正文、公式、数值、勾选状态、顺序和警告。相同输入两次输出应一致。内置示例共用模块目录，另用独立断言锁定边界。组合测试通过只能说明所检查的条件成立。
2. **阅读器检验**。在工作室编辑同一源稿，分别下载简洁、学术和彩笔版。在实际阅读器逐项登记表头错位、公式裸露、颜色丢失、关键内容不可见。按阅读器和版本分别统计正确显示项数 / 适用项数。无色规则无需考核颜色保留。
3. **转录评估**。真实手稿留在仓库外。按来源文档划分开发集与保留集，同页不同裁切放在同一组。固定模型版本、提示、上下文和输入顺序，对各版本用独立会话重复转录。随机隐藏版本后逐项对照原图。文字、数学、结构、图像分别报告正确项数 / 适用项数，同时列出增写、漏页、错符号与未标疑点。高风险错误单列，避免被均分掩盖。
4. **定位差异**。同一页看源稿、生成 Markdown 和实际阅读器三个结果。源稿已错先查识别，固定源稿仍错查规则，只有显示错查兼容性。只用固定源稿比较渲染，可隔离模型波动。开发中不要用保留集反复调整模板。
