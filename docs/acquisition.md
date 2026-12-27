# 获取与入库

## 建档

- 查机构目录、作者署名变体和单位时间线，再交叉查期刊、OpenAlex、Crossref、PubMed、知网、万方和机构库。去掉单位限制复搜。`searches.csv` 写日期、来源、检索式、过滤、命中数、导出路径与遗漏。
- `catalog.csv` 保留表头，UTF-8，ID 唯一。DOI 去前缀并忽略大小写查重。无 DOI 用题名、作者、卷期与页码消歧。`work_type` 用 article、preprint、abstract 等。候选直达链接填 `publisher_pdf_url`，开放版本另填 `oa_pdf_url`。标识符、署名线索和自动聚类不能单独确认归属。
- `identity` 初始 pending。交叉核对原文署名、同期机构、团队与公开档案后填 verified 或 excluded，并把具体理由和来源写入 basis。排除项保留。不同版本关联，不重复计数。

## 下载与入库

默认由 AI 使用教育网机构权限获取出版版。用户明确自行下载的批次只维护清单和接收文件。

1. **查存量。** `python3 -m review status C` 校验来源并更新 `queue.md`。先核对 `inbox/` 中的文件，再补缺件。
2. **选渠道。** 英文期刊优先查出版社，缺正式版时主动查 ProQuest（可用机构 IP 认证）等馆订库，国外学位论文可首选 ProQuest PQDT。中文文献优先查期刊官网、知网，再查万方、维普等。共享并复用同刊有效入口，取得正式版即可停止找正文。
3. **取全文。** 优先用 Chrome 从 DOI、期刊或图书馆入口确认机构访问，复用已有认证会话，逐篇低频下载。Chrome 不可用或下载受阻时，同一轮改用其他已认证浏览器，或运行 `python3 -m review fetch C P` 尝试直接下载。`fetch` 成功后文件仅存入 `inbox/`，仍须核对。不得导出 Cookie、令牌或绕过授权。
4. **补材料。** 仍缺正式版再查 [Unpaywall](https://data.unpaywall.org/data-format)、PubMed Central、Europe PMC、机构库或作者公开存档。版本分开标注。另查补充材料、数据、代码和[冻结注册](https://help.osf.io/article/330-registrations)。可读权限与再分发权限分开核。会议摘要独立列出。
5. **报缺件。** 记录实际尝试，生成链接、脚本报错或提示转浏览器均不算浏览器尝试。可用路径均失败后，汇总编号、题名、可点击入口、失败原因和投递位置。

### 批量下载与浏览器操作

- 可并行查找入口、跨站下载。同站由一个智能体复用会话，确认当前下载已启动再点下一篇。遇知网滑块等验证，暂停该站其他请求，按[长期授权](../AGENTS.md)在当前页面完成验证后再继续。遇 429 按站点指示等待。单篇受阻或需本人登录时先处理其他条目。
- 点击后若无明显变化，先查系统弹窗、新标签页、下载列表和下载目录，避免重复点击。预览 PDF 时用阅读器下载。确认属于本次任务后，自行处理网页、浏览器及系统原生的下载许可和保存对话框，核对路径，重名另存。
- 等下载完成，将文件放入本案 `inbox/`。分工时由主智能体核实实际文件。对照 PDF 首页题名、署名和 DOI 核对题录，区分正式版、预印本与附录。文件名和参考文献 DOI 只作线索。打不开、缺页、重复或歧义单列处理，不覆盖原件。
- 确认下载完成后，及时关闭自己打开且不再需要的标签页，保留仍需复用的检索页和认证会话。任务结束时清理自己的临时标签页，勿关闭用户原有或其他智能体仍在使用的页面。

### 登记与清理

核对完成后，按实际值替换示例参数。`--matched` 确认文件对应论文，作者身份另核。`--rights` 如实登记原件的获取与使用条件。评论中适当引用局部截图按[报告规范](reporting.md#原文截图与复算)另核。

```sh
python3 -m review add C P private/cases/C/inbox/paper.pdf --matched --kind article --version VoR --origin '公开入口及取得日期' --rights '机构订阅，仅供内部阅览'
python3 -m review match C SOURCE_ID verified --reason '首页题名、署名与 DOI 对应' --version VoR --origin '实际来源及日期' --rights '实际权限'
python3 -m review match C SOURCE_ID rejected --reason '错配的具体依据'
```

- `add` 和 `match … verified` 写入记录后自动清理本件副本。范围限本案 inbox（含子目录）和 `~/Downloads` 顶层，按归档 SHA-256 比对，跳过符号链接、隐藏项和下载中的文件。异版另核，不按文件名删除。后续从 `sources/` 读取归档路径。
- 批末用 `python3 -m review clean C --apply` 补清重复下载和权限受限时的残留，去掉 `--apply` 可预览。仅处理匹配仍有效的材料。清理失败无需重新登记，解决权限或校验问题后重试。
- `kind` 支持 article、supplement、notice、data、code、registration。版本如 VoR、AAM、preprint-v2。未知填 unknown，不虚构取得渠道。核过的匹配变化由 match 留痕。错配不删记录。校验值变化先保护两个版本，禁止把新值直接写回旧记录。
- 审查开始与对外成稿前核实期刊、[Crossmark](https://www.crossref.org/documentation/crossmark/)、[Crossref 更新记录](https://www.crossref.org/documentation/retrieve-metadata/retraction-watch/)。逐次写 `updates.csv`，注明日期、检索范围、通知链接、受影响行和重算结果。未查见限于已查来源。
