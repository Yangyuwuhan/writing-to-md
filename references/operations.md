# 项目与复核操作

以下 `P` 是项目目录。工作目录为 Skill 所在目录。所有命令接受路径中的空格和中文。

## 输入与提交

```bash
python scripts/flow.py start --input "输入目录" --work "P" --rule study --review-mode quick
python scripts/flow.py batch --work "P"
python scripts/flow.py status --work "P"
python scripts/flow.py finish --work "P" --title "笔记"
```

可以输入 PDF、PNG、JPEG、WEBP、TIFF、BMP 或包含这些文件的目录。目录仅处理顶层支持的文件，数字自然排序。原稿副本保存在 `input/`，页图保存在 `pages/`。输入目录与项目分开。重复使用已有项目时跳过 start。

逐页提交可运行 `python scripts/flow.py page --work P --page 3 --file P/incoming/page-003.json`。未给文件时从标准输入读取。可附 `--figures 2 --tables 1` 校验已知数量。图片按唯一坐标计，裁切表格只计入表格。批量可用 `--dir` 另选数组目录，用 `--pages 1,3-5 --figures 3=2 --tables 3=1` 限定范围和计数。单个失败不会撤销同批其他成功页，命令会返回非零状态。先看 failed，再单独重交。

## 何时再次读图

| 选项 | 自动生成材料的页 | 交付条件 |
| --- | --- | --- |
| quick | 无 | 机器检查通过，疑点仍在报告 |
| focused | 含疑点、警告或裁图的页 | 这些页均已登记 |
| full | 所有已提交页 | 每页都已登记，包括空白页 |

在 start 设置默认等级。finish 可以用 `--review-mode full` 或 `--review-mode focused` 临时提高等级。重试时带上同一个参数。若有缺失的复核记录，交付会停止，原交付包保留。已存在 final 时加 `--force` 才会重建，旧包自动改名备份。

1. 查看自动生成的 `checks/visual-review.html`，其中含原图、文字、疑点、裁框与新旧差异。也可手动运行 `python scripts/flow.py review --work P --pages 2,4`。自选页预览会更新面板，其他页的登记不受影响。
2. 核对原文、所有公式端点、图中标签、旁注和表内空白。用 `python scripts/flow.py reframe --work P --page 4 --box 1=90,230,870,640 --force` 按对照图上的序号改框。可多次传入 `--box`。同一坐标被复用时同步调整。
3. 对需要改字的页重写对应数组，再运行 `python scripts/flow.py batch --work P --pages 4 --force`。页面文字、原图、规则快照或版本变化会令原登记失效。修订后重新打开当前对照。
4. 只对已实际核对的页执行 `python scripts/flow.py review --work P --checked 2,4`。重新执行 finish。登记是操作者对已完成目视复核的声明。

## 版本和测量

```bash
python scripts/flow.py history --work P --page 4
python scripts/flow.py restore --work P --page 4 --revision 1 --force
python scripts/flow.py metrics --work P
```

`history/page-NNN/vNNNN/` 保留已接收源数组、规范页和摘要。恢复会新增版本。被校验退回的输入与原因放入同页 `rejected/`。自动检测到的外部改动在下次覆盖前也会归档。避免直接修改 `transcripts/`。原始数组与归档可能含有敏感文字，仅在自己保管的项目中保留。

成功交付时 `metrics/summary.json` 记录申请提交的页数、首次通过率、退回次数、修订数、改框数、待确认块数、JSON 与成稿字节数。首次通过率分母含只有退回记录的页。脚本耗时为启动、提交、改框、复核、恢复和交付各次命令执行时间之和，包含失败尝试，排除只读统计和状态查询。项目经过时间包括等待。模型 token、推理时长和账单只能由宿主提供，此处不推算。

## 整理交付包

```bash
python scripts/package.py archive "P/final" --into "资料库"
python scripts/package.py split "P/final" --part 1-3 "上篇" --part 4-6 "下篇" --into "资料库"
python scripts/package.py merge "资料库/上篇" "资料库/下篇" --title "合订本" --into "资料库"
```

使用 V3 完整交付包。拆分和合并会重排页码、重写图片路径和脚注引用、同步疑点及目视范围。原包保持不动。`cleanup.py --work P` 默认为预演，实际清理会移除页图、当前源稿、草稿和复核材料，之后不能继续正常编辑项目。保留可复现记录时不要执行清理。
