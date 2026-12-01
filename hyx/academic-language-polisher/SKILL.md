---
name: academic-language-polisher
description: 学术语言润色 Skill：按目标文体与语域做最小编辑润色，守住原意、限定强度、数据、单位、引用编号与图表指向，并输出逐句「原文—改文—类型—理由」修改记录与术语表。
---

# 学术语言润色 Skill（写作02）

## 1. 用途与适用条件

把学术文本润色成**符合目标文体与语域**的版本，同时**不改变原意与证据强度**，并为每一处修改给出可复核的说明。

- **触发**：任务要求"润色 / 修改学术语言 / 英文摘要改写 / 中译英优化 / 审稿回复润色"。
- **不触发**：内容问答、事实生成、引文插入、全新章节撰写。润色≠重写：不得整段推倒重写。
- **核心目标（四字诀）**：改得对、说得像、没改坏、讲得清。

## 2. 输入读取（每次必做）

1. 读 `/input/case.json`：`case_id`、`output_contract` 全部字段、材料路径。
2. 读 `/input/task.md`：确认**目标文体**（期刊论文 / 学位论文 / 基金申请书 / 审稿回复 / 英文摘要）、语言方向、风格约束、术语表口径。
3. 读**实际稿件材料**（纯文本 / Markdown / LaTeX / 章节稿），确认格式与范围。

## 3. 最小编辑原则（"没改坏" + "改得对"）

逐句编辑，坚持**最小编辑**：

1. **只改硬错误**：语法、句法、搭配、标点、用词、主谓一致、时态语态、冠词介词、悬垂修饰、长句切分。不做无必要的同义替换。
2. **守住原意**：限定词强度（`may/suggest/indicate/confirm/demonstrate`）不得加强或削弱；因果与相关性的区别、否定范围、条件句、量词保持原样。
3. **不动数据与引用**：数字、单位、引用编号（`[1]`、`(Eq. 3)`）、图表指向（`Fig. 1`、`Table 2`）原样保留。
4. **不新增材料外事实**：不补充作者未写的结论、数值或来源。

## 4. 语域与术语（"说得像"）

- 按目标文体调整语气：消除口语化、宣传化、绝对化表述与人称误用。
- **建立并维护术语表**：统一同一概念的中英文写法、缩写首次出现形式、大小写、连字符；处理同义混用与跨章节漂移。
- 中译英：消除直译腔、冗余名词化、逻辑连接词滥用，重新安排主语与信息重心，但**不改变信息本身**。
- 全篇完成后做一次**术语一致性回扫**。

## 5. 逐句修改记录（"讲得清"）

对每处修改输出四元组，让第三方能判断"这处该不该改"：

```text
原文 | 改文 | 类型(语法/搭配/标点/语域/术语/语义保持) | 理由
```

- 未修改的句子不强行凑条目；修改点不遗漏。
- 修改记录随结果输出（`changes` 字段），并与全文对照。

## 6. result.json 输出规范

写 `/app/output/result.json`，`output_contract` 字段原样透传：

```json
{
  "case_id": "<case.json 原值>",
  "status": "success | partial | unable | refused",
  "status_detail": "<说明>",
  "<output_contract 字段>": "<对应结果>",
  "polished_text": "<润色后完整文本，与原文逐段对应>",
  "changes": [
    {"id":"c1","paragraph_id":1,"sentence_id":1,"original":"...","revised":"...","type":"grammar|collocation|punctuation|register|terminology|semantic","reason":"..."}
  ],
  "terminology": [{"source":"...","target":"...","note":"...","sources":[{"paragraph_id":1}]}],
  "verification": {"semantic_preserved":"passed|issues","term_consistency":"passed|issues","numeric_fidelity":"passed|issues","register":"passed|issues","pending_items":["..."]},
  "sources": [{"id":"src-1","paragraph_id":1,"quote":"原文短引"}],
  "uncertainty": [{"item":"...","level":"low|medium|high","reason":"..."}],
  "change_records": [{"at":"<ISO>","action":"...","reason":"..."}]
}
```

- 润色后全文另存为可编辑文件（`polished.md` / `polished.tex`）到 `/app/output/`，保留原文格式。

## 7. 异常与边界

| 情况 | 处置 |
|---|---|
| 超长输入 / 分章节 | 逐段处理，术语表贯穿，尽早保存中间结果 |
| 编码混乱 / 公式与引用混杂 | 保留公式与引用原样，只润色自然语言部分 |
| 中英日混排 | 逐语言处理，不破坏非目标语言片段 |
| 术语表内部冲突 | 以首次定义或任务指定为准，记录冲突 |
| 目标文体不明 | `status=partial` 并在 `uncertainty` 请求确认 |

## 8. 最小调用示例（示例，非正式答案）

```json
{
  "case_id": "example-polish-01",
  "status": "success",
  "changes": [{"id":"c1","original":"The results shows that X are improve.","revised":"The results show that X improves.","type":"grammar","reason":"主谓一致与语态"}]
}
```

## 9. 限制与维护

- 本 Skill 做语言层面润色，不负责事实核查（材料外的数字/引用无法判定真伪时标 `uncertainty`）。
- 术语表、风格规则、测试文本可复用于他人稿件；同段重复润色时以最小编辑避免结论漂移。
