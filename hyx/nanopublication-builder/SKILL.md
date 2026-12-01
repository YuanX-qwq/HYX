---
name: nanopublication-builder
description: Nanopublication 构建 Skill：把论文段落拆成单一可验证断言，为每条断言绑定最小充分证据片段与原文位置，输出含主体/关系/证据/来源元数据的机器可读结构。
---

# Nanopublication Skill（阅读14）

## 1. 用途与适用条件

把论文中的关键结论拆成**可独立判断真假的断言**，为每条断言绑定**最小充分证据**与**原文位置**，并输出**机器可读**的结构（供下游程序直接解析）。

- **触发**：任务要求"Nanopublication / 断言拆解 / 证据绑定 / 结构化知识单元"。
- **不触发**：摘要总结、图谱构建（图谱是节点-边，本任务是断言-证据）。
- **核心目标（四字诀）**：拆得细、对得上、追得回、读得懂。

## 2. 输入读取（每次必做）

1. 读 `/input/case.json`：`case_id`、`output_contract` 全部字段、材料路径、要求的关系类型/字段。
2. 读 `/input/task.md`：确认拆解范围与序列化格式。
3. 读**实际材料**，定位结论句所在段落（可先用文档解析能力获取段落 ID 与页码）。

## 3. 断言拆解规则（"拆得细"）

1. 每个断言是**单一、可验证**的主张，不能把整段话塞进一个字段。
2. 复合句拆开：并列、因果、条件从句分别成条；保留各自的条件与限定范围。
3. 每条断言含：`subject`（主体）、`predicate`（关系/谓词）、`object`（客体）、`condition`（适用条件，如"在 X 条件下"）、`polarity`（肯定/否定/不确定）。
4. 关系类型用**受控词表**：`claims`、`supports`、`refutes`、`uses`、`compares`、`predicts`、`causes`、`correlates_with`、`is_instance_of`、`has_property` 等；映射不到的用 `relates_to` 并说明。

## 4. 证据绑定（"对得上"）

- 每条断言绑定**最小充分证据片段**：能单独支撑该断言的原文引用（`quote`）+ 位置（`paragraph_id`、`page` 若提供、`section`）。
- 区分**直接证据**（原文明说）与**间接推论**（需推理）：间接推论标 `evidence_kind: "inference"` 并在 `uncertainty` 说明。
- 找不到支撑片段的断言：标 `evidence_status: "unsupported"`，不硬凑。

## 5. 来源元数据与可追溯（"追得回"）

- 记录论文标识：`source_id`（如 DOI）、标题、作者、年份、版本/来源。
- 每条断言 → 证据 → 来源（论文/作者/年份/版本）链路完整，他人可据此回到原文。
- 去重与合并：相同断言合并并记录合并依据；断言冲突显式保留，不强行合并。

## 6. 序列化（"读得懂"）

- 输出符合约定字段与序列化形态（JSON），可直接被下游程序解析，无需人工清洗。
- 字段名与类型固定；空值用 `null`，不省略键。

## 7. result.json 输出规范

写 `/app/output/result.json`，`output_contract` 字段原样透传：

```json
{
  "case_id": "<case.json 原值>",
  "status": "success | partial | unable | refused",
  "status_detail": "<说明>",
  "<output_contract 字段>": "<对应结果>",
  "source_metadata": {"source_id":"<DOI或来源ID>","title":"...","authors":[],"year":null,"version":"..."},
  "assertions": [
    {
      "assertion_id": "a1",
      "subject": "...",
      "predicate": "claims|supports|refutes|uses|...",
      "object": "...",
      "condition": "null 或条件描述",
      "polarity": "positive|negative|uncertain",
      "evidence": [{"quote":"原文短引","paragraph_id":1,"page":1,"section":"Results","evidence_kind":"direct|inference"}],
      "evidence_status": "supported|inference|unsupported",
      "confidence": "high|medium|low",
      "sources": [{"source_id":"<DOI>","paragraph_id":1,"page":1}]
    }
  ],
  "merges": [{"ids":["a1","a2"],"reason":"同义断言合并依据"}],
  "conflicts": [{"ids":["a3","a4"],"note":"冲突说明"}],
  "verification": {"granularity":"passed|issues","evidence_alignment":"passed|issues","traceability":"passed|issues","schema_valid":"passed|issues"},
  "sources": [{"id":"src-1","source_id":"<DOI>","paragraph_id":1,"page":1,"quote":"..."}],
  "uncertainty": [{"item":"...","level":"low|medium|high","reason":"..."}],
  "change_records": [{"at":"<ISO>","action":"...","reason":"..."}]
}
```

- 完整的 nanopublication 列表可另存为 `assertions.json` 到 `/app/output/`。

## 8. 异常与边界

| 情况 | 处置 |
|---|---|
| 断言找不到支撑片段 | `evidence_status=unsupported`，`uncertainty` 说明 |
| 断言与证据冲突 | 保留冲突并进 `conflicts`，不强行统一 |
| 扫描件无文本层 | 先 OCR，低置信度进 `uncertainty` |
| 证据跨图表 | 以图表题注/编号为定位，标注 `figure/table` |
| 字段缺失（无 DOI/作者） | 保留 `null` 并说明，不臆造 |

## 9. 最小调用示例（示例，非正式答案）

```json
{
  "case_id": "example-np-01",
  "status": "success",
  "assertions": [{"assertion_id":"a1","subject":"Drug X","predicate":"claims","object":"reduces metric Y","evidence":[{"quote":"X reduced Y by 5%","paragraph_id":2}]}]
}
```

## 10. 限制与维护

- 拆解粒度与关系词表可按学科扩展；本 Skill 给出可复用的最小字段字典。
- 机器可判定字段（主体/关系/极性）与人工确认项（推论强度）分开标注。
