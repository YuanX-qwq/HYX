---
name: citation-manager
description: 参考文献与引用管理 Skill：从稿件与文献库出发，完成引用插入定位、正文—文末编号连锁更新、文献去重归并、格式转换与字段补齐、来源核验与论断—文献一致性检查。
---

# 参考文献与引用管理 Skill（写作04）

## 1. 用途与适用条件

从一份真实稿件和一份文献库出发，完成引用插入、编号更新、去重、格式转换与来源核验，交付**可继续编辑的稿件**与**同步的文献表**。

- **触发**：任务要求"插引用 / 重排编号 / 文献去重 / 格式转换（BibTeX、RIS、EndNote、GB/T 7714、APA）/ 引用核验"。
- **不触发**：纯润色、引言写作（那是另一题）。
- **核心目标（四字诀）**：挂得对、编得顺、收得净、对得上。

## 2. 输入读取（每次必做）

1. 读 `/input/case.json`：`case_id`、`output_contract` 全部字段、材料路径。
2. 读 `/input/task.md`：确认目标引用制（顺序编码制 / 著者—出版年制 / 脚注）、目标规范（GB/T 7714—2015、APA 版本等）、稿件与文献库格式。
3. 读**实际稿件**与**实际文献库**文件；识别每条文献的字段（题名、作者、DOI、卷期页、文献类型标识）。**以实际文件为准**。

## 3. 引用插入与定位（"挂得对"）

- 引用要插到**真正需要来源支撑的那句话/那个位置**，不是整段末尾或图表注附近。
- 识别论断句（需要证据的主张），选择合适引用形式；处理一句多引（`[1,2]` / `[1–3]`）与多句一引。
- 引用与论断匹配：所引文献的主题与结论**真的支撑该论断**，逐句可说明。

## 4. 编号更新与交叉引用（"编得顺"）

- 插入、删除、调序、合并章节后，正文标记与文末列表**双向同步**重排。
- 编号连续、交叉引用（图表注、附录、脚注）与上标样式一致；顺序编码制按首次出现顺序编号。
- 文末列表序号与正文标记一一对应，无悬空引用、无重复编号。

## 5. 文献去重与归并（"收得净"）

- 同一文献以中英文题名、预印本与正式版、不同数据库导出形式重复出现时，合并成一条并给出**合并判据**。
- 判据：DOI 相同 > 题名+作者+年份相同（归一化大小写/标点）> 卷期页相同。
- **避免误合并**同名作者的不同文献：DOI/题名不一致则保留为不同条目。

## 6. 格式转换与字段补齐（"对得上"的前置）

- 在 BibTeX / RIS / EndNote / CNKI 导出与目标规范之间转换，保留 DOI、卷期页、文献类型标识、作者格式、中英文混排与标点差异。
- 缺失字段：能从库中其它条目或 DOI 可靠推断才补，否则标 `[missing: 字段名]`，不臆造。
- 转换后逐条校验字段完整性。

## 7. 来源核验与一致性检查（"对得上"）

- 通过 DOI / 数据库检索 / 原文比对核验条目**真实性**，检出编造条目与元数据错配。
- 逐句判定正文论断与所引文献是否对应；证据不足的句子显式标记 `[引用不足/待核]`。
- 核验结论写入 `verification`：真实、错配、证据不足、无法核验分别列出。

## 8. result.json 输出规范

写 `/app/output/result.json`，`output_contract` 字段原样透传：

```json
{
  "case_id": "<case.json 原值>",
  "status": "success | partial | unable | refused",
  "status_detail": "<说明>",
  "<output_contract 字段>": "<对应结果>",
  "citation_style": "numeric|author-year|footnote",
  "reference_standard": "GB/T 7714-2015 | APA 7 | ...",
  "manuscript": {"path":"<输出稿件相对路径>","renumbered":true,"note":"..."},
  "references": [{"index":1,"citation_key":"...","fields":{"title":"...","authors":[],"year":null,"doi":null,"journal":"...","volume":null,"issue":null,"pages":null},"dedup_of":["..."],"sources":[{"library_id":"..."}]}],
  "citation_mapping": [{"location":"正文段落/句子","refs":[1,2],"claim":"...","match":"matched|mismatch|insufficient","note":"..."}],
  "dedup": [{"merged_into":1,"removed":[3],"reason":"DOI 相同"}],
  "verification": {"renumbering":"passed|issues","dedup":"passed|issues","field_completeness":"passed|issues","authenticity":"passed|issues","claim_match":"passed|issues","pending_items":["..."]},
  "sources": [{"id":"src-1","library_id":"...","field":"...","quote":"..."}],
  "uncertainty": [{"item":"...","level":"low|medium|high","reason":"..."}],
  "change_records": [{"at":"<ISO>","action":"...","reason":"..."}]
}
```

- 修改后的稿件（如 `manuscript.md`/`.tex`）与同步文献表（`references.bib` / `references.json`）写入 `/app/output/`。

## 9. 异常与边界

| 情况 | 处置 |
|---|---|
| 文献库字段缺失 | 标 `[missing]`，不臆造 |
| DOI 解析失败 | 保留库中元数据，`uncertainty` 记录无法核验 |
| 条目歧义 | 保留为不同条目，记录待人工确认 |
| 编号冲突 | 全量重排并记录改动 |
| 稿件格式不支持 | `status=partial`，说明可处理范围 |

## 10. 最小调用示例（示例，非正式答案）

```json
{
  "case_id": "example-cite-01",
  "status": "success",
  "references": [{"index":1,"citation_key":"smith2024","fields":{"title":"Example","doi":"10.xxx/example"}}],
  "citation_mapping": [{"location":"引言第2段","refs":[1],"match":"matched"}]
}
```

## 11. 限制与维护

- 来源核验受可访问数据库/网络约束；无法核验时如实标注，不虚构"已验证"。
- 去重规则、格式映射表可复用；支持的目标规范按任务要求扩展。
