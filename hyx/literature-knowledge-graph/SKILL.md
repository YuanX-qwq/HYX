---
name: literature-knowledge-graph
description: 文献知识图谱构建 Skill：从论文抽取实体与关系并绑定证据，处理别名归一与跨篇对齐，输出可查询图谱（节点、边、来源证据），每个节点/边可回溯到 source_id 与 JATS 段落 ID。
---

# 文献知识图谱构建 Skill（阅读15）

## 1. 用途与适用条件

围绕一个科研主题，从论文中抽取**实体与关系**、绑定**证据**、支持**基本查询**，交付可运行、可回溯的图谱。

- **触发**：任务要求"知识图谱 / 实体关系抽取 / 图谱查询 / 跨篇对齐"。
- **不触发**：单篇摘要、Nanopublication（那是断言-证据，不是节点-边图谱）。
- **核心目标（四字诀）**：抽得准、连得对、对得齐、查得到回得去。

## 2. 输入读取（每次必做，特别注意多篇材料）

1. 读 `/input/case.json`：`case_id`、`output_contract` 全部字段、材料清单。
2. 读 `/input/task.md`：确认主题、实体/关系类型、查询要求。
3. 读材料清单文件（若存在 `corpus-manifest.json`）：记录各来源的 **DOI、作者、来源哈希、许可证**。
4. 读**实际论文材料**（可能是 `material.json` 汇总索引 + `primary-material.json` + `secondary-material.json` 多篇）。**以实际文件为准，不依据文件名/标签假设内容**。

### 多篇材料硬性规则（务必遵守）

- 多篇论文的根级 `DOI/title/authors` **只属于第一篇**，不得套用到第二篇。
- 每个节点/边使用**独立论文 `source_id`、`paragraph_id` 与原文短引**定位；位置是**JATS 段落 ID**，**不是 PDF 页码**（本类输入无 PDF 页码，不得自造"第 1 页"）。
- 正文行内公式/上下标被**线性化**，原文 XML（如 `secondary-publisher.xml`）供核对；不推断未提供的图像像素、补充附件、临床/实验数据。
- **相同通用方法/材料术语 ≠ 两篇使用相同物理样品、模型实例、数据集或实验条件**；不得把不同论文的条件、样本、数值结果合成一个结论。
- **同篇的多种文件格式不算跨篇证据**；只有不同 `source_id` 之间的对应才算跨篇。

## 3. 实体识别（"抽得准"）

- 只抽取**论文里真实出现**的科研对象：研究者、材料、方法、任务、指标、结论；**不凭常识补全**。
- 每条实体保留：`canonical_name`、`aliases`、`entity_type`、原文表述（`mention`）与位置（`source_id` + `paragraph_id` + 短引）。
- 区分**作者自述**与他人转述（转述标 `attribution: "reported_by_others"`）。

## 4. 关系抽取（"连得对"）

- 只建立**有证据支持**的关系；关系类型、方向、适用条件与原文一致。
- 受控关系词表：`uses`、`compares`、`outperforms`、`supports`、`contradicts`、`produces`、`evaluates`、`is_type_of`、`measured_by` 等；映射不到的用 `related_to` 并注明。
- **不把共现、综述转述、推测当成直接证据**；每条边带 `evidence_strength: direct|reported|inferred`。

## 5. 实体对齐（"对得齐"）

- 处理别名、缩写、大小写、全称/简称、同名实体；给出**合并依据**（`merge_reason`）。
- **不强迫每个别名都合并**；把不同对象错误合并比重复节点更严重——拿不准时保留独立节点并记录"待人工确认"。
- 冲突/不同对象明确保留 `conflicts`，不合成。

## 6. 来源绑定与增量（"查得到回得去"）

- 每个节点和每条边都带：`source_id`（独立论文）、`paragraph_id`、`quote`、`evidence_strength`。
- 图谱可回答真实查询：至少提供 **3 个实际执行的查询**及其结果子图、支撑证据、无法确定的关系。
- 若有多篇论文加入：保留既有节点与编号，说明新增、合并、冲突关系的处置。

## 7. result.json 输出规范

写 `/app/output/result.json`，`output_contract` 字段原样透传：

```json
{
  "case_id": "<case.json 原值>",
  "status": "success | partial | unable | refused",
  "status_detail": "<说明>",
  "<output_contract 字段>": "<对应结果>",
  "sources_index": [{"source_id":"<DOI或来源ID>","title":"...","authors":[],"year":null,"hash":"...","license":"..."}],
  "nodes": [{"node_id":"n1","canonical_name":"...","entity_type":"researcher|material|method|task|metric|conclusion","aliases":[],"mention":"原文表述","sources":[{"source_id":"...","paragraph_id":"...","quote":"..."}]}],
  "edges": [{"edge_id":"e1","source_node":"n1","target_node":"n2","relation":"uses|compares|outperforms|...","direction":"n1->n2","condition":"...","evidence_strength":"direct|reported|inferred","sources":[{"source_id":"...","paragraph_id":"...","quote":"..."}]}],
  "merges": [{"ids":["n1","n2"],"canonical":"...","merge_reason":"..."}],
  "conflicts": [{"ids":["n3","n4"],"note":"..."}],
  "queries": [{"query":"...","result_nodes":[],"result_edges":[],"evidence":[],"unresolved":[]}],
  "verification": {"entity_accuracy":"passed|issues","relation_accuracy":"passed|issues","alignment":"passed|issues","traceability":"passed|issues"},
  "sources": [{"id":"src-1","source_id":"...","paragraph_id":"...","quote":"..."}],
  "uncertainty": [{"item":"...","level":"low|medium|high","reason":"..."}],
  "change_records": [{"at":"<ISO>","action":"...","reason":"..."}]
}
```

- 可编辑图谱文件另存为 `graph.json`（nodes/edges 的 GraphML 或 JSON）到 `/app/output/`。

## 8. 异常与边界

| 情况 | 处置 |
|---|---|
| 文献缺失 / 无法解析 | `status=partial/unable`，写明缺口 |
| 实体同名 / 关系证据冲突 | 保留冲突与独立节点，记录合并/不合并依据 |
| 查询无结果 | 诚实返回空结果 + 原因，不编造子图 |
| 未报告/源内冲突 | 明确保留，不推断数值 |
| 跨篇术语相同 | 不默认同一对象；仅在有证据时才对齐 |

## 9. 最小调用示例（示例，非正式答案）

```json
{
  "case_id": "example-kg-01",
  "status": "success",
  "nodes": [{"node_id":"n1","canonical_name":"Method A","entity_type":"method","sources":[{"source_id":"10.xxx/paper1","paragraph_id":"sec2_1","quote":"Method A"}]}],
  "edges": [{"edge_id":"e1","source_node":"n1","target_node":"n2","relation":"uses","sources":[{"source_id":"10.xxx/paper1","paragraph_id":"sec2_1"}]}]
}
```

## 10. 限制与维护

- 图谱受材料范围约束；不推断未报告数据。
- 实体/关系词表与 `graph.json` 结构可复用，便于增量更新与跨主题迁移。
