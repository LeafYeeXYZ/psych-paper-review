# 单篇核查 · AI 按需选用

从论文最依赖的结论倒推证据。按研究设计跳读对应小节，允许跳出清单、组合方法、临时写脚本。跨文、注册、原始数据、图像和新方法见 [advanced.md](advanced.md)。

## 自主探索

- 独立读方法、表注和结果。问“若作者描述完全成立，别处还必须出现什么？”从意外吻合、矛盾或细节提出可证伪猜想，随时追加探索，不必等常规扫描结束。
- 找区分力强的检验。例如，若量表仅反向计分 `Y=a−X`，同样本应同时满足均值互补、SD 不变、与未改变量的相关反号。用一项发现线索，写下预测，再查其余项。核对是否还有换题、分组或样本变动。
- 优先尝试推翻猜想。逐一改变有依据的分母、计分、缺失、校正或版本。区分原文支持的解释与仅数学可行的解释。已看过全部结果就如实标探索，另找推导、数据或独立复核，不把事后挑中的吻合当作独立验证。
- 新检验简记触发点、假设、已看材料、预测、尝试范围、反例和结果。新算法加合成相容例、植错例、误报反例。探索可产生候选，公开陈述按[报告规范](reporting.md)另核。

## 取证与覆盖

- 按论文版本 → 研究 → 波次 → 组别 → 模型 → 行列定位。回到原页二次读取，保存文件页、印刷页、原值与末位零，检查负号、单位、星号、跨页表头和上下三角。先核勘误。按原口径复算，传播各输入末位半单位的舍入误差。
- 下列命令以合成 CSV 演示。实案换为核过的私有输入，命令、版本、输入输出和失败尝试留在本轮 `runs/`。`coverage.csv` 按方法和单位填 `eligible = checked + skipped`，未知分母写 NA，区分未提取、不适用、未决、相容及候选处置。定向复查不用来估算全集异常率。
- `compatible` 本项可相容，`not_ruled_out` 仅通过必要条件，`incompatible` 在所填前提下冲突，`skip` 跳过，`unresolved` 未判定。先排除转录和模型错误，再查局部展示、统计推断或主结论是否受影响。无法确定错误在哪一列时分情景报告。

## 人数、比例、df

- 分列功效目标、招募、排除、有效参与者、试次和模型观测。仅同一分母且互斥穷尽才验加总。百分比反推整数人数区间，再查能否同时加总。加权、多选另算。0/1 比例 p 满足样本方差 `s²=np(1−p)/(n−1)`。
- 成对 t 的 df 用完整配对数减 1，等方差独立 t 用两组总数减 2，普通 Pearson r 用成对有效人数减 2。Welch、混模、聚类稳健、重复测量校正和多重插补另建模型。

## 检验统计量与 p

`Rscript --vanilla tools/check_p.R examples/p-values.csv`

- 仅确认未校正时填 `adjustment=none`。双侧 t/r/z 填 two，右尾 F/chisq 填 right。df1 精确正整数，F 加 df2，z 两列空。分数 df、尾侧不明、校正检验另查。
- 统计量区间映射到尾概率。p 等号考虑舍入，不等号按阈值。z=1.96 可对应 .04941–.05058，不能排除 p<.05。F(2,24)=4.50 对应约 .02182–.02198，与 p<.001 冲突，.05 判断不变，.01 会变。
- 例如，t(56)=2.04 双侧 p≈.046，四组等 n 的 Tukey 比较 `ptukey(2.04*sqrt(2),4,56,lower.tail=FALSE)` 得 .186。先查比较族。[statcheck](https://statcheck.io/) · [方法论文](https://doi.org/10.3758/s13428-015-0664-2)

## 量表均值与样本 SD

`python3 -m review scores examples/scores.csv`

- `scheme=complete_equal` 仅等权、完整、连续整数格点、个人得分未先舍入。n 为本格人数。单题或整数总分用 items=1 及该分数理论界。同范围 k 题平均用 items=k 及单题界。SD 可空，填则分母 n−1。跳级、缺题、转换分、估计边际均值另查。
- 均值区间乘 nk 必含整数总和 T。n=9 单题 1.3 可来自 12/9，1.30 不行。每人整数和的平方和 Q 与 T 同奇偶，`s²=(Q−T²/n)/((n−1)k²)`。同 T 下均分使 Q 最小，推向端点使 Q 最大。界内仍有空隙，脚本对小规模频数穷举。超预算或随机搜索失败不能断言无解。找到可行总和不能还原个体答卷。
- 有原始 α 时可再约束题目方差。交叉复算参考 [scrutiny / GRIM、GRIMMER、DEBIT](https://cran.r-project.org/web/packages/scrutiny/vignettes/consistency-tests-in-depth.html)、[BRIMMER 预印本](https://doi.org/10.31234/osf.io/4v7pe_v1)、[strait](https://github.com/ianhussey/strait)、[unsum / CLOSURE](https://cran.r-project.org/web/packages/unsum/readme/README.html)。注明软件版本和假设。

## Pearson 相关阵与标准化 OLS

`Rscript --vanilla tools/check_matrix.R --same-sample-pearson examples/correlations.csv --same-model-ols examples/coefficients.csv`

- 仅查相关阵时省略 OLS 选项及文件。确认同批完整观测、未加权。按组、波次拆上下三角，另存对角信度，补成对角 1 的对称阵。[逐对删除](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/cor.html)可能自然非半正定。
- 最小特征值低于 −(舍入误差矩阵最大绝对行和 + 数值容差) 才排除纯舍入。三组相关 .71、.71、.00 的最小特征值约 −.00409，界 .01。若印成 .710、.710、.000，界降至 .001。
- 两表 `analysis_id` 一致、样本与编码相同、含截距、全预测变量、未调整 R²。验 `Rxx β=rxy` 和 `βᵀrxy=R²`，逐式通过不保证共同解。抑制效应可使 r=.10 与 β=−.20 同时成立，如 `.60×.50−.20=.10`。[psych 教程](https://cran.r-project.org/web/packages/psychTools/vignettes/mediation.pdf)

## 按设计追加约束

| 设计 | 可用预测与排错 |
|---|---|
| 回归 / 中介 | 常规零假设检验用同尺度 B/SE，SE 区间含 0 暂停。简单线性同样本、同协变量、无交互、未标准化时验 ab 与 c=c′+ab。bootstrap 区间可不对称 |
| 方差分析 | 常规单变量 F 的同效应偏 η²=F×df1/(F×df1+df2)。普通、广义 η² 或稳健近似 F 另算 |
| 信度 | 完整等权总分的[原始 α](https://stats.oarc.ucla.edu/spss/faq/what-does-cronbachs-alpha-mean/)=k/(k−1)×(1−Σ题方差/总分方差)。题均分 SD 先乘 k。标准化 α、ω 另算 |
| 纵向 / 多层 | [按波次](https://apastyle.apa.org/jars/quant-table-4.pdf)查回访、补样和家庭/班级层级。重返、FIML 可使 n 不单调 |
| SEM / CLPM / RI-CLPM | 查跨时等值、约束、估计量与拟合指标来源。区分个体内外效应及稳健校正 |
| 网络 / ERP | 核对节点、偏相关、正则化、时窗、电极参考、有效试次、校正。布局相似和极性翻转可有技术原因 |
| 随机干预 / 元分析 | 查注册、分配单位、偏离、终点和缺失，见 [INSPECT-SR](https://inspect-sr.com/)。综述查效应方向、权重、共享队列与依赖 |

[心理学方法综述](https://doi.org/10.1177/09593543241311861) · [COSIG](https://cosig.net/) · [指南介绍](https://doi.org/10.1371/journal.pbio.3003817)
