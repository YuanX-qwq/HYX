---
name: paper-structured-notes
description: 文献总结与结构化笔记 Skill：按论文自身章节骨架生成对齐笔记，字段化记录研究问题、数据、方法、发现与限制，每条关键笔记带原文锚点，可检索、可比较、可复用。
---

# 文献总结与结构化笔记 Skill（阅读10）

## 1. 用途与适用条件

把一篇真实论文整理成**保留研究结构、关键证据和限制条件**、可继续复用的结构化笔记，而不是一段压缩后的通读摘要。

- **触发**：任务要求"总结论文 / 做结构化笔记 / 论文卡片 / 知识点清单 / 证据链接"。
- **不触发**：纯翻译、问答、图谱构建。
- **核心目标（四字诀）**：对得上、留得住、找得回、用得上。

## 2. 输入读取（每次必做）

1. 读 `/input/case.json`：`case_id`、`output_contract` 全部字段、材料路径、要求的笔记字段/模板。
2. 读 `/input/task.md`：确认输出形式（章节总结 / 论文卡片 / 知识点清单）与字段要求。
3. 读**实际材料**并解析出章节结构、段落与图表（可先用文档解析能力）。**以实际文件为准**。

## 3. 笔记骨架（"对得上"）

- **按论文自身章节**组织笔记（Introduction / Methods / Results / Discussion / Conclusion…），保留章节编号与论证顺序，**不套用通用摘要模板**。
- 每个章节笔记包含：目的、方法、关键结果、结论，以及章节之间的承接关系。
- 摘要层额外给一份"研究问题→方法→主要发现→局限"的顶层卡片，字段与正文章节对齐。

## 4. 字段化抽取（"留得住"）

统一字段（按任务要求增删），逐字段从原文抽取：

```text
research_question / hypothesis
data (来源、规模、版本、划分)
methods (关键步骤、参数、条件)
main_findings (数值、效应方向、显著性)
conclusions
limitations (明确写出的局限与前提条件)
```

- **尤其记录让结论成立的前提条件**：样本范围、实验设置、假设、适用边界。
- 数值与变量逐字照录，不四舍五入、不改写。
- 术语与缩写首次出现给全称，后续统一。

## 5. 锚点回链（"找得回"）

- 每条关键笔记（论断、数值、方法、局限）都带 `sources`：`section` + `paragraph_id` + `page`（若材料提供页码）+ `quote`（原文短引）。
- **锚点粒度与可核验性匹配**：关键数值与结论精确到句；一般概括可到段。
- 区分**原文陈述**与**笔记者的推断**：推断需显式标注 `inference` 并说明依据。

## 6. 可用性（"用得上"）

- 输出**可检索、可比较**的结构：章节层级 + 统一字段 + 稳定 ID，便于多篇论文并排比较。
- 知识点条目去重、避免自相矛盾；同义表述归一，冲突显式保留并标注。
- 明确哪些字段可机器判定、哪些必须人工确认（写入 `verification`）。

## 7. result.json 输出规范

写 `/app/output/result.json`，`output_contract` 字段原样透传：

```json
{
  "case_id": "<case.json 原值>",
  "status": "success | partial | unable | refused",
  "status_detail": "<说明>",
  "<output_contract 字段>": "<对应结果>",
  "paper_card": {"title":"...","authors":[],"year":null,"research_question":"...","data":"...","methods":"...","main_findings":[],"conclusions":"...","limitations":[]},
  "sections": [{"section_id":"1","number":"1","heading":"Introduction","purpose":"...","methods":"...","results":"...","conclusion":"...","key_points":[{"id":"kp-1","text":"...","kind":"finding|method|claim|limitation","sources":[{"paragraph_id":1,"page":1,"quote":"..."}]}]}],
  "knowledge_points": [{"id":"kp-1","concept":"...","definition":"...","relation":"...","sources":[...]}],
  "verification": {"chapter_alignment":"passed|issues","field_completeness":"passed|issues","anchor_validity":"passed|issues","conflicts":[{"item":"...","note":"..."}]},
  "sources": [{"id":"src-1","section":"Methods","paragraph_id":1,"page":2,"quote":"..."}],
  "uncertainty": [{"item":"...","level":"low|medium|high","reason":"..."}],
  "change_records": [{"at":"<ISO>","action":"...","reason":"..."}]
}
```

- 可编辑笔记全文另存为 `notes.md`（Markdown，含锚点）到 `/app/output/`。

## 8. 异常与边界

| 情况 | 处置 |
|---|---|
| 扫描件/加密文档 | 先解析/OCR；无法读取时 `status=partial/unable` 并写明 |
| 双栏错序 | 先修正阅读顺序再抽取 |
| 图表公式缺失 | 记录缺失，不从描述中臆造数值 |
| 超长文 | 按章节分批抽取，尽早保存中间结果 |
| 非中文论文 | 按原文语言抽取，笔记主语言按任务要求 |

## 9. 最小调用示例（示例，非正式答案）

```json
{
  "case_id": "example-notes-01",
  "status": "success",
  "paper_card": {"research_question":"Example question","main_findings":[{"text":"Example finding","sources":[{"paragraph_id":3,"quote":"..."}]}]}
}
```

## 10. 限制与维护

- 笔记质量受原文解析质量约束；不新增材料外事实。
- 字段字典（`paper_card`/`knowledge_points`）可复用，便于同一领域多篇论文并排比较。
