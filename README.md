# writing-to-md

把清晰的手写图片或 PDF 转录成 Markdown，保留公式、表格和原图裁切。交付包可以直接归档，也能按页拆分或合并。

## 通过 Agent 安装

复制下面的提示词发给你的 Agent。

```text
请从 https://github.com/Yangyuwuhan/writing-to-md 下载完整的 writing-to-md 技能，按你所在 Agent 的技能发现机制安装。使用准备好的 Python 解释器运行技能目录内的 scripts/doctor.py，告诉我安装位置和检查结果。
```

## 手动安装

克隆仓库或下载并解压完整仓库，将目录放到你的 Agent 支持的技能位置。保留 `SKILL.md`、脚本、参考文档和资源文件。使用 Python 3.10+，在技能目录运行以下命令。若系统命令为 `python3` 或 `py -3`，用它替换 `python`。

```text
python -m pip install "Pillow>=10.0"
python scripts/doctor.py
```

处理 PDF 时，在同一 Python 环境补装 PDF 引擎，再运行自检。

```text
python -m pip install "pypdfium2>=4.30"
```

[Agent 工作流](SKILL.md) · [操作手册](references/operations.md) · [许可证 AGPL-3.0](LICENSE)
