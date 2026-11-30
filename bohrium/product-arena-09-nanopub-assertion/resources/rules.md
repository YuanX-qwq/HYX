# 判定规则 — nanopub-assertion v1.0

每条规则给出触发条件、严重级、可复现的判定依据。`checks[].rule` 即本表编号，
评审可以按编号在原文上重放。

## 原子性 / 拆分

| 规则 | 作用 | 依据 |
| --- | --- | --- |
| S1 | 句切分 | `。！？` 直接断句；`.!?` 后须为大写/数字/括号，且前词不在缩写表（e.g./i.e./et al./Fig./Eq.） |
| S2 | 子句拆分 | `;`、`, and`、`, which`、`，并且/但/而` 两侧都含动词且各 ≥3 词时拆开；关系从句单独成条，主语由先行词承担 |
| S3 | 丢弃碎片 | 无主语、无动词、首字母小写、纯引用簇（≥3 个 `[`）、>70 词 的片段不进结果，计入 `skipped_no_subject` |
| S4 | 图注过滤 | 以 Fig./Table/图/表 + 编号开头的句子直接丢弃，不与前句拼接 |
| S5 | 噪声过滤 | 含 URL、版权符、arXiv 标记，或数字占比 >18% 的行（表格、页眉）丢弃 |

## 断言质量

| 规则 | code | 严重级 | 触发条件 | 处理 |
| --- | --- | --- | --- | --- |
| R0 | `NP-EVIDENCE-OK` | info | 所有锚点均在引文中 | 记录通过，便于统计覆盖率 |
| R1 | `NP-BROAD` | medium | 含 all/every/所有 等全称量词且无条件限定 | 保留，提示需限定范围 |
| R2 | `NP-EVIDENCE-INSUFFICIENT` | high | 锚点缺失（主语头/动词/宾语头/数字之一不在引文） | 保留，`status` 降 `partial` |
| R3 | `NP-NO-VERB` | high | 无受控动词，回退的 -ed/-ing 猜测也失败 | 保留供人读，不导出为事实 |
| R4 | `NP-RELATION-DIRECTION` | medium | 关系为 outperforms/improves/reduces 等且宾语含 by/被 引导的施事 | 提示主宾可能颠倒，不自动改写 |
| R5 | `NP-NUM-UNIT` | low | 数字无单位（小数或 ≥3 位），且非 `56-layer` 这类复合形容词 | 提示单位缺失 |
| R6 | `NP-PROVENANCE-INCOMPLETE` | medium | 首页未找到 DOI 与 arXiv | 记录，`status` 降 `partial` |
| R7 | `NP-HEDGED` | info | may/might/suggest/可能/提示 等 | 标 `modality=tentative`，不得当事实复用 |
| R8 | `NP-NEGATED` | info | not/never/不/未/无法 等 | `negated=true`，极性随断言携带 |
| R9 | `NP-NUMERIC-CONFLICT` | medium | 同一 (主语, 关系, 指标) 出现两个不同数值且单位相同 | 两条都标记，进 `results.conflicts` 与 `uncertainty` |

## 证据最小充分性

1. 锚点集合 = 主语头（首个实词）+ 动词原形出现形式 + 宾语头（前两个实词）+ 所有数字。
2. 在断言所在句中取覆盖全部锚点的最短连续窗口，向两侧扩到词边界。
3. 窗口 <60 字符时扩到所在子句/整句，保证引文可被独立阅读。
4. 锚点不在本句（常见于 These/It 开头）时，向前最多回看两句，`scope=cross-sentence`。
5. 仍缺锚点则记 R2，并把缺失项写进 `anchors_missing`。

## 置信度（启发式，非概率）

```
score = 0.4*证据锚点完整度 + 0.3*是否有受控关系 + 0.2*证据范围(句内 1.0/跨句 0.6)
        + 0.1*来源完整度(有 DOI/arXiv 1.0/否则 0.3) - 0.15*high 级检查数
截断到 [0.05, 0.90]；≥0.8 high，≥0.55 medium，其余 low
```

`basis` 字符串把上述因子写出来，评审可核对，不需要信任分数本身。

## 冲突判定边界

- 只在主语非代词、宾语含明确指标词（error/accuracy/F1/mAP/loss/BLEU/准确率…）时比较。
- 单位不同（% vs 层）不算冲突；同一断言内的多个数字不参与比较。
- 命中即"需人工判断范围"，不判定谁对谁错。

