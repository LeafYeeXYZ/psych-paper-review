# 心理学论文核查 · AI 执行流程

从仓库根运行。`C` 是个案编号，`P` 是论文编号，`I` 是可单独回答的问题。默认只读 `private/cases/C/scope.md` 和当前任务对应章节。编号均不复用。

**完整审查须交付同一份对外报告的 PDF 和离线单文件 HTML。** 完整核查记录留在内部，公开稿[优先纳入影响主要结论的重大问题](reporting.md#选材顺序)。两版均可独立阅读和复算关键数字。只验收 PDF 排版，无需检查 HTML 跨平台兼容性。核查结束后按[报告规范](reporting.md)出稿并提供两个本地链接，无需另行授权。本仓库不负责对外发布。

| 任务 | 动作 | 按需读取 |
|---|---|---|
| 建档或续接 | 新建 `python3 -m review init C`，续接 `python3 -m review status C` 刷新 queue.md | [获取](acquisition.md) |
| 补件 | 先看 inbox 和缺件清单。AI 用 `python3 -m review fetch C P`，受限接手浏览器 | [下载与入库](acquisition.md#下载与入库) |
| 审查 | 先读主张及设计，再选取或创造检验。保留反例和不支持猜想的证据 | [单篇](ai_forensic_methodology.md) · [跨文与原始材料](advanced.md) |
| 记录与复核 | `python3 -m review issue C I` 建单项记录，逐项核实证据、替代解释、隐私与引用范围 | [内部记录](reporting.md#内部) |
| 交付对外报告 | 逐项预检，用 `report` 生成 HTML，另行导出 PDF，核对两版内容和 PDF 排版，更新并核对集中存放的 PDF 副本 | [生成与交付](reporting.md#生成与交付) |

公开稿从[统一模板](../templates/public.html)起稿，参见[离线合成样稿](../examples/public-demo.html)。[首页和目录](reporting.md#首页与目录)之后逐项呈现问题、APA 题录、证据与复算。改通用版式时同步更新模板、规范，并运行 `python3 -m review demo` 重建样稿。通用程序在 `review/` 或 `tools/`。个案文件按用途写入 `private/cases/C/`。

`private/reports/` 集中存放各案公开报告的最新 PDF 副本，按 `S000_Author.pdf` 命名，分别填入个案编号和核查对象姓名。

`catalog.csv` 存题录，`sources/` 指向 `private/library/` 原件，`searches.csv` 记检索，`updates.csv` 记版本。`studies.csv` 按研究单元对齐。`runs/` 存输入、代码、输出与探索记录。`coverage.csv` 记分母及处置，`issues/` 串联证据。`reports/internal/` 保存内部稿、排版源和验收记录，`reports/public/` 只放定稿 `report.pdf` 和 `report.html`。

## 回归检查

Python 3.9+，base R。`fetch` 联网，其测试使用模拟响应。排版另需 fonttools、brotli 与本地 Maple Mono NF CN Regular/Bold。`python3 -m review demo` 仅用合成模板重建样稿。

```sh
python3 -m unittest discover -s tests -v
Rscript --vanilla tests/test_check_p.R
Rscript --vanilla tests/test_matrix.R
git status --short --untracked-files=all
```
