---
name: litkg-evidence
description: "Build an evidence-bound literature knowledge graph over two real papers: extract entities (study, author, method, dataset, metric, task, sample, claim), align aliases across papers with explicit merge / do-not-merge reasons, add only cue-grounded typed relations with conditions, bind every node and edge to a JATS paragraph id plus a verbatim quote, run at least six real graph queries, and export a readable graph (JSON/CSV/GraphML/Cypher/HTML). Use for 文献知识图谱 / literature KG / entity alignment / relation extraction / source binding / graph query / incremental update on two-paper cases."
---

# 阅读15｜文献知识图谱构建 — litkg-evidence

针对「两篇独立论文 → 一张证据绑定的知识图谱」的可运行 Skill。核心不是让模型凭常识补全概念，
而是**先把候选压到可核验的文本片段，再让每个节点/边带着 `source_id + JATS 段落 ID + 原文短引` 落地**。

## 何时用 / 不用

- 用：输入是 `primary-material.json` + `secondary-material.json`（+ `corpus-manifest.json` / `material.json`）
  的两篇论文段落；需要实体、对齐、关系、来源绑定、查询、增量更新中的任意组合。
- 不用：单篇文献综述写作；需要图像像素、补充附件或底层实验数据的推断；把 PDF 页码当定位符
  （本题位置一律是组织方 JATS 段落 ID，本 Skill 不会把自建页码称作原文页码）。

## 核心承诺（可被机械验证）

| 承诺 | 实现 | 验证方式 |
| --- | --- | --- |
| 每条节点/边可回查 | `quote` 必须是所引段落的**逐字子串** | `verify_evidence()`，不通过即丢弃并记入 `qc.json` |
| 位置是 JATS 段落 ID | 只接受 `paragraph_id`，不换算页码 | `locator_type: jats_paragraph_id`；缺 id 时标 `pid_scheme=derived_sequential` |
| 不把共现当证据 | `uses` / `compares_with` / `cites_as_background` 三分类 | 每条边带 `strength` 与 `conditions` |
| 不跨篇合并实例 | `dataset/sample/study/claim/author` 一律不跨篇合并 | 同名 → `same_name_as` 边 + `conflicts` 记录 |
| 数值不跨篇汇总 | `reports.value` 按来源保存，`pooled_value` 恒为 null | `values_not_pooled` 冲突记录 |
| 可增量 | 先建第一篇，再加第二篇，旧 id 原样保留 | `incremental_diff.json` 的 `preserved_pct` |

## 输入

```
/input/case.json                 # case_id、input_dir、primary/secondary 文件名
/input/primary-material.json     # 原论文：title/doi/authors + paragraphs[{paragraph_id, section, text}]
/input/secondary-material.json   # 新增论文，独立元数据（不要把第一篇的 DOI/作者套给它）
/input/corpus-manifest.json      # DOI、作者、来源哈希、许可证
/input/material.json             # 两篇段落汇总索引
```
字段名兼容常见变体（`text/content/body`、`paragraph_id/pid/id`、`section/heading`）；段落也可嵌套在
`sec`/`sections` 数组里。解析失败会退化为「目录内所有含段落的 JSON」，并在 `changes` 里说明。

## 工作流（3 步 + 可选 1 步审核，2–4 次模型请求/案例）

1. **跑机器层**
   ```bash
   python3 scripts/run_case.py --case /input/case.json --out /app/output
   ```
   产出 `result.json`、`kg.json`、`nodes.csv`、`edges.csv`、`kg.graphml`、`kg.cypher`、`kg.html`、
   `queries.json`、`qc.json`、`incremental_diff.json`。此步不需要模型，秒级完成，确定性输出。

2. **看 `qc.json` 与 `kg.html`**：读 `checks`（是否全 pass）、`dropped`（被丢弃的条目及原因）、
   `nodes_per_source`。任何 `pass=false` 都要在最终说明里写清，不许掩盖。

3. **（可选，推荐）人工/Agent 审核一轮**
   ```bash
   python3 scripts/run_case.py --case /input/case.json --out /app/output \
       --decisions /app/work/decisions.json
   ```
   `decisions.json` 只做三件事：`reject_nodes`（段落短引表明它不是该类型实体）、
   `retype_nodes`（如把被误判为 method 的 `Jurkat` 改为 sample）、`reject_edges`。
   **只能删/改类型，不能新增没有原文证据的节点**——新增一律回到第 1 步的候选里找引文。

4. **交付自检**：`result.json` 的 `case_id` 与输入一致；`results.nodes/edges/alignments/queries/conflicts`
   五个键齐全；`queries` 中 `executed=true` 的至少 3 条且带 `evidence`；`uncertainty` 里保留未报告与冲突项。

## 实体与关系口径

- 实体 8 类（`vocab/entity_types.json`）：`study / author / method / dataset / metric / task / sample / claim`，
  id 前缀固定 `s: a: m: d: k: t: x: c:`，类型命名空间可避免同名冲突。
- 关系 10 类（`vocab/relation_types.json`）：`uses / compares_with / cites_as_background / evaluates_on /
  reports / outperforms / has_task / supports / same_name_as / conflicts_with`。
- `uses` 只在「第一人称使用」或「方法/材料章节」出现时建立；引言里的提及一律
  `cites_as_background`；`outperforms` 只在句子里出现明确方向词时建立，否则不建边。
- 每条边的 `conditions` 记录适用范围（如 `scope: the pancreas dataset`）；句中未说明时写
  `not stated in the evidencing sentence`，不补猜。

## 对齐口径

四条动作，全部写进 `results.alignments` 并带依据段落：
`merge_within_source`（同篇全称/简称）、`merge_alias_expansion`（括号定义）、
`merge_cross_source`（**仅** `metric/task/method`，同形且无来源限定）、
`do_not_merge_type_collision`（同名不同类型）。

跨篇**永不合并**：`dataset / sample / study / claim / author`。同名数据集 → 两条 `same_name_as` 边
+ 一条 `conflicts`（`kind=same_name_different_instance`），说明「仅名称相同，未报告共享 accession /
样本表 / 预处理」。详见 `resources/alignment_policy.md`。

## 查询

`run_queries()` 在刚建好的图上真实执行 6 条（`resources/query_catalog.md`）：两篇共用方法及其条件、
同一指标各自报告值（拒绝合并计算）、同名数据集是否同一批数据、谁声称优于谁、哪些关系未定/仅背景、
增量更新差异。答不出的写进 `undetermined`，不编。

## 输出契约

`result.json` 顶层：`case_id, task_id, status, results{nodes,edges,alignments,queries,conflicts},
sources, uncertainty, changes, artifacts, metadata`。完整字段见 `resources/output_contract.json`，
结构校验见 `schemas/kg.schema.json`。`status` 取 `success|partial|failed`：
任何 `checks` 失败、任何 `quote` 校验失败、或只有一篇材料可读时，必须 `partial/failed` 并在
`uncertainty` 说明。

## 资源与运行约束

- 纯标准库，Python ≥3.10，无网络请求；`requirements.txt` 为空依赖。
- Skill 资源 ≤50 个 UTF-8 文本文件、单文件 ≤500KB、总量 ≤2MB、无符号链接。
- 单案例运行时间与段落数线性相关（示例 141 段 ≈ 1 秒），远低于 900 秒预算；不消耗模型请求。
- 三次重复运行输出逐字节一致（除 `metadata.generated_at`），`tests/selftest.py` 的 T6 验证这一点。

## 失败处理

| 情况 | 行为 |
| --- | --- |
| 找不到 primary/secondary | 退化为扫描输入目录；仍无段落 → `status=failed` + 原因，不产出空图谱冒充成功 |
| 某个 quote 与段落不符 | 丢弃该条 + `qc.dropped` 记录 + `uncertainty` 说明 |
| 只有一篇可读 | 单篇建图，`status=partial`，不伪造第二篇节点 |
| 段落文本被线性化（公式/上下标） | 保留原始字形，不推断公式数值；冲突进 `conflicts` |
| 组织方给的是 PDF 页码而非 JATS ID | 不换算。记录 `pid_scheme` 并说明定位不可回查，要求补 JATS ID |

## 自检

```bash
python3 tests/selftest.py        # 6 项：逐字引文/跨篇指标合并/同名数据集不合并/增量 id 保留/查询证据/确定性
```
