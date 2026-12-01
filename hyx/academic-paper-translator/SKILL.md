---
name: academic-paper-translator
description: 科研文献翻译 Skill：术语表驱动、按语义分段、段号对齐的双语对照翻译，翻译后强制校验数字/单位/公式/引用/否定关系，并让每段译文可回链到原文。
---

# 文献翻译 Skill（阅读03）

## 1. 用途与适用条件

把真实科研论文（或指定段落区间）翻译成**术语一致、段落完整、关系准确、可核验**的双语对照结果。

- **触发**：任务要求"翻译论文/段落/摘要/图表题注"并交付双语对照。
- **不触发**：纯润色、纯摘要、问答。翻译≠改写：必须保留原意、限定强度、数字单位与逻辑关系。
- **核心目标（四字诀）**：术语稳、段落全、关系准、可核验。

## 2. 输入读取（每次必做）

1. 读 `/input/case.json`：记录 `case_id`、`output_contract` 全部字段、材料路径、目标语言（如中译英 / 英译中）与范围（全文或段落区间）。
2. 读 `/input/task.md`：确认翻译范围、术语表口径、输出格式要求。
3. 读**实际材料文件**（PDF/文本/JSON），提取待译原文。**先解析原文**（可用文档解析能力）再翻译，不要凭标题假设内容。
4. 若原文是扫描件，先 OCR 并在 `uncertainty` 记录低置信度区。

## 3. 术语表驱动（"术语稳"）

1. **先建术语表**：从原文抽取领域术语、缩写、专有名词、变量符号，给出规范译名（英译中给出中文译名，中译英给出英文）。
   - 同一术语在标题、摘要、正文、图注、结论**必须使用同一译名**。
   - 缩写首次出现时写全称；大小写、连字符、复数形式统一。
2. **术语表要真正被执行**，不是写在提示里：翻译过程中逐段对照术语表回填，翻译完成后做一次全篇术语一致性回扫。
3. 术语表随结果输出（`terminology` 字段），并标注每条术语的出处页码/段落。

## 4. 分段与双语对齐（"段落全"）

1. 按**语义边界**切分：以原文段落为单位，跨页/跨栏/跨章节的段落先合并再翻译，避免漏段、重复、错位。
2. 每段译文带**段号**，与原文段号一一对应（`paragraph_id`）；图表题注、表头、公式编号、文献引用标记一并纳入对齐。
3. 输出**双语对照**：原文与译文段落级对应，保留句号边界与段落结构。

## 5. 翻译保真规则（"关系准"）

翻译时逐项守住，不得因通顺而改变：

- **数字与单位**：数值、单位、量级、范围、百分比一律照实保留（必要时换算并注明）。
- **公式与符号**：公式、上下标、希腊字母、变量正斜体保留或转 LaTeX，编号不变。
- **引用标记**：文献编号、图/表编号、`(Eq. 3)`、`[12]` 等原样保留并对齐。
- **否定与限定**：否定范围、`only / except / not necessarily / may / suggest / indicates` 等限定词强度不得加强或削弱。
- **逻辑关系**：因果、让步、条件、比较关系与原文一致；指代对象（this/it/前者/后者）在译文中明确无歧义。
- **人名机构名**：用通行译法；无法确定的保留原文并进 `uncertainty`。

## 6. 译后核验（"可核验"）

翻译完成后逐段自检，输出 `verification` 清单：

1. 术语一致性：同一术语译名全篇统一。
2. 段落完整性：段号一一对应，无漏译/重译/错位。
3. 数字/单位/公式/编号：逐项对照原文。
4. 否定与限定强度：逐句核对。
5. 译不准处：明确标注 `[待人工确认]` 与原因，不"含混带过"。

## 7. result.json 输出规范

写 `/app/output/result.json`，`output_contract` 字段原样透传：

```json
{
  "case_id": "<case.json 原值>",
  "status": "success | partial | unable | refused",
  "status_detail": "<说明>",
  "<output_contract 字段>": "<对应结果>",
  "source_language": "<原文语言>",
  "target_language": "<目标语言>",
  "terminology": [{"source":"...","target":"...","abbrev":false,"note":"...","sources":[{"paragraph_id":1,"page":1}]}],
  "segments": [{"paragraph_id":1,"page":1,"section":"Introduction","source":"原文…","translation":"译文…","sources":[{"paragraph_id":1,"page":1,"quote":"原文短引"}]}],
  "figure_captions": [{"id":"Fig.1","source":"...","translation":"..."}],
  "table_headers": [{"id":"Table 1","source":["..."],"translation":["..."]}],
  "verification": {"term_consistency":"passed|issues","segment_completeness":"passed|issues","numeric_fidelity":"passed|issues","relation_fidelity":"passed|issues","pending_items":["..."]},
  "sources": [{"id":"src-1","paragraph_id":1,"page":1,"type":"paragraph","quote":"..."}],
  "uncertainty": [{"item":"...","level":"low|medium|high","reason":"..."}],
  "change_records": [{"at":"<ISO>","action":"...","reason":"..."}]
}
```

- 完整双语对照正文另存为可编辑文件（如 `translation.md`）到 `/app/output/`。
- `status=partial` 时写清哪些段落未译、为什么。

## 8. 异常与边界

| 情况 | 处置 |
|---|---|
| 文字层缺失/扫描件模糊 | OCR 后翻译，低置信度进 `uncertainty` |
| 公式/表格为图片 | 保留原图引用位置，标注"以原图为准" |
| 参考文献无法解析 | 保留原文引用标记，不臆造全称 |
| 原文残缺/语言混杂 | 标注 `[残缺/混排]`，能译部分译出，缺口写明 |
| 超出预算 | 尽早保存已译段落，`status=partial` 并记录进度 |

## 9. 最小调用示例（示例，非正式答案）

任务：将论文摘要译为中文并给出术语表。

```json
{
  "case_id": "example-trans-01",
  "status": "success",
  "segments": [{"paragraph_id":1,"source":"We show that X improves accuracy by 3.2%.","translation":"我们表明 X 将准确率提升了 3.2%。"}],
  "terminology": [{"source":"accuracy","target":"准确率","sources":[{"paragraph_id":1}]}]
}
```

## 10. 限制与维护

- 依赖原文解析质量；扫描件与复杂公式会降低保真度，此时以"如实标注"优先。
- 术语表应随领域更新；本 Skill 的术语抽取规则可复用于新学科文献。
