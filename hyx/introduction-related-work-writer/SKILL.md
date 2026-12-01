---
name: introduction-related-work-writer
description: 引言与相关工作写作 Skill：按「研究背景→相关工作→研究空白→贡献」四段结构起草，相关工作按路线分组比较，空白由已引文献缺口推出，贡献与正文方法/图表/结果一一对应，引用逐条可核。
---

# 引言与相关工作写作 Skill（写作08）

## 1. 用途与适用条件

依据真实论文材料，起草**可直接进入论文的引言与相关工作**，四个部分齐全且彼此承接，引用落在具体论断上。

- **触发**：任务要求"写引言 / 整理相关工作 / 补引用 / 研究背景 / 贡献表述"。
- **不触发**：纯润色、方法章节写作、参考文献格式转换。
- **核心目标（四字诀）**：立得住、分得清、说得实、对得上。

## 2. 输入读取（每次必做）

1. 读 `/input/case.json`：`case_id`、`output_contract` 全部字段、材料路径。
2. 读 `/input/task.md`：确认体裁（期刊/学位/基金）、目标期刊风格、引用格式、语言。
3. 读**实际材料**：本文方法/实验底稿、参考文献库、以及可获得的被引文献信息。**以材料为准，不编造材料外事实**。

## 3. 研究背景（"立得住"）

- 从**领域脉络、具体问题、技术约束**入手，交代"为什么这个问题现在值得做"。
- 避免"近年来受到广泛关注"式的空转铺垫；背景要指向**具体的未解决问题**。

## 4. 相关工作组织（"分得清"）

- 按**问题 / 方法 / 技术路线**分组比较，不是逐篇摘要拼接、也不是按时间罗列。
- 同一维度上比较各工作的**取舍**（问题设定、方法路线、数据与评价方式）；准确转述各工作的结论、适用条件与局限。
- 转述他人工作时：忠实原文，标注是"原文结论"还是"本文作者的概括/判断"。

## 5. 研究空白（"说得实"）

- 空白由**已引文献的共同限制、未覆盖场景或相互冲突结论**推出，不是空泛声称。
- 明确本文工作如何填补该空白，与空白一一对应。
- 有依据的断言写为事实；作者判断显式标注为"本文认为/据本文分析"。

## 6. 贡献表述（"对得上"）

- 把方法、实验和结论压缩为**可核对的贡献条目**；每条贡献都能在正文（方法/图表/结果）中找到对应证据。
- 不夸大适用范围；贡献条数与正文证据一一对应。
- 引用覆盖：关键工作、代表性工作、近期进展被覆盖；引用元数据准确、格式统一，论断与引用一一对应。

## 7. result.json 输出规范

写 `/app/output/result.json`，`output_contract` 字段原样透传：

```json
{
  "case_id": "<case.json 原值>",
  "status": "success | partial | unable | refused",
  "status_detail": "<说明>",
  "<output_contract 字段>": "<对应结果>",
  "draft": {"background":"...","related_work":"...","research_gap":"...","contributions":["..."]},
  "related_work_groups": [{"group":"按问题/方法/路线","works":[{"ref_id":1,"summary":"...","limitation":"...","sources":[{"library_id":"..."}]}]}],
  "gap_derivation": [{"gap":"...","from_refs":[1,2],"how_this_work_fills":"..."}],
  "contributions": [{"id":"c1","statement":"...","evidence_in_paper":"方法/图表/结果定位","sources":[...]}],
  "citation_mapping": [{"location":"背景/相关工作/空白/贡献","refs":[1],"claim":"...","match":"matched|mismatch|insufficient","note":"..."}],
  "verification": {"background_grounded":"passed|issues","grouping":"passed|issues","gap_derivation":"passed|issues","contribution_alignment":"passed|issues","citation_coverage":"passed|issues","pending_items":["..."]},
  "sources": [{"id":"src-1","library_id":"...","quote":"..."}],
  "uncertainty": [{"item":"...","level":"low|medium|high","reason":"..."}],
  "change_records": [{"at":"<ISO>","action":"...","reason":"..."}]
}
```

- 成稿正文另存为 `introduction.md`（或 `.tex`）到 `/app/output/`。

## 8. 异常与边界

| 情况 | 处置 |
|---|---|
| 材料不足 | 显式标注 `[材料不足]`，不编造背景 |
| 文献库为空 | 指出引用缺口，不虚构文献 |
| 引用查不到原文 | 保留可得的元数据，标注"待核" |
| 空白缺乏依据 | 不硬凑空白；说明"现有材料不足以推导明确空白" |
| 目标期刊格式未知 | 采用通用学术格式并标注 |

## 9. 最小调用示例（示例，非正式答案）

```json
{
  "case_id": "example-intro-01",
  "status": "success",
  "draft": {"background":"Example grounded background","contributions":["Example contribution"]}
}
```

## 10. 限制与维护

- 本 Skill 起草与核对分离：成稿后必须逐条核对引用与论断的对应关系。
- 分组方法、证据表、核对清单可复用；按学科/语言扩展。
