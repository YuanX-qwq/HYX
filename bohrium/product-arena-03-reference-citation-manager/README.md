# reference-citation-manager

一个只依赖 Python 标准库的引用管理 Skill：给定「稿件 + 文献库」，完成**挂得对**（把引用贴到真正需要来源的那句话）、**编得顺**（插入/删除/合并后重编号并同步文末列表）、**收得净**（DOI / 预印本 / 中英文同源条目归并并给出判据）、**对得上**（逐条判定正文论断与被引文献是否对得上，并给出词重叠证据）。

不联网。DOI 只做形态与注册机构前缀核验，输出里一律标 `verified_shape`，不写 `verified_online`。

## 快速开始

```bash
python3 scripts/refcite.py run --case examples/demo/case.json --out examples/demo/out
python3 tests/selftest.py          # 断言契约不变量，退出码 0 = 全通过
```

平台运行时（输入挂载在 `/input`，产物写到 `/app/output`）：

```bash
python3 scripts/refcite.py run --case /input/case.json --out /app/output
```

## 输入

- 稿件：`.md` 或 `.tex`；标注可为 `[@key]`、`\cite{key}`、旧式数字 `[3]`/`[3-5]`。
- 文献库：`.bib`（BibTeX，支持嵌套花括号）、`.ris`（TY/ER 块）、CNKI 风格纯文本行，格式自动识别。
- case 文件：`case_id`、`task_id`、`manuscript`、`library`、`target_style`（`GB/T 7714-2015` / `APA`）。

## 输出

`result.json` 合同见 `resources/output_contract.json`，产物清单：

| 文件 | 用途 |
| --- | --- |
| `manuscript_revised.md` | 已插入引用并重编号，可直接继续编辑 |
| `references.md` | 目标格式的编号文献表，编号与正文一致 |
| `references_formatted.json` | 每条记录的编号/文本/DOI/状态 |
| `library_merged.bib` | 去重合并后的文献库，可被下一轮重新解析 |
| `audit.html` / `audit.json` | 论断 × 文献的证据表，人工复核用 |

`status` 三态：`success` / `partial` / `failed`。出现元数据错误、悬空 key 或超范围数字时一律降为 `partial`，不以 `success` 掩盖。

## 示例案例（EXAMPLE-CITE-004）

两段中文稿件 + 9 条 BibTeX，故意埋了五类问题：

1. `li2021` 与其 arXiv 预印本 `li2021_preprint` → 应合并（`R-PREPRINT`）。
2. `liu2020` 与 `li2021` 同题不同首作者 → **拒绝合并**（`R-TITLE-SAME-AUTHOR-DIFF`）。
3. `wang2024` 与 `wang2024_zh` 中英文同 DOI → 应合并（`R-DOI`）。
4. `zhang2023` 的 DOI 前缀 `10.9999` + 年份 2031 → `DOI_SUSPECT_REGISTRANT` + `YEAR_IMPLAUSIBLE`，`status` 降 `partial`。
5. 正文里 `文献[12]` 超出文献库范围、段末孤立 `[@wang2024]`、以及三句带论断 cue 却没引用的句子。

实际运行结果：

```
status=partial
records 9 -> 7, merged_groups 2 (R-PREPRINT, R-DOI), refused_merges 2
placements 2, unsupported 1, dangling_numbers [12]
metadata_issues 5 (error 2)
```

`manuscript_revised.md` 中：

- `已有研究表明[1]，稀疏注意力可将计算成本降低 41%。` — 标记落在 cue 子句结束处，不再出现 `已有研究[1]表明`。
- `与已有工作相比，路由策略在小样本图谱上的提升更明显[2]。` — 段末孤立的 `[@wang2024]` 被移到论断句，`placement=moved-from-paragraph-end`。
- `该结果优于此前报道的基线。` — 有 cue、库里无同主题条目，进入 `uncertainty`，不硬塞引用。
- `文献[12]` 未被改写，进入 `uncertainty` 并令 `status=partial`。

## 设计要点

- **引用插入位置**：`clause_end()` 把标记放在 cue 所在子句的逗号/句号之前，而不是 cue 词之后或段末。一句只挂一条来源，除非第二条得分差 < 0.02。
- **去重判据**：并查集，规则按 `R-DOI` → `R-PREPRINT` → `R-TITLE-NORM` → `R-TITLE-FUZZY` → `R-BILINGUAL` 顺序匹配；同题不同首作者显式拒绝。保留字段最全者，补字段来源写进 `field_provenance`。
- **重编号**：单一 token 正则同时处理 `[@key]`、`\cite{}`、裸数字，按阅读顺序编号，连续区间压缩成 `1-3`，未引用条目按库顺序追加。
- **一致性**：`strong ≥ 0.34 / weak ≥ 0.16 / mismatch < 0.08 / undetermined`，证据串形如 `token overlap 0.42 with title '…'`；中文句子靠内置 CJK↔English 概念桥（单细胞→single-cell、注意力→attention 等）参与比对。

## 已知限制

- DOI 不联网解析，形态合规不代表真实存在。
- 论断匹配是词面重叠，`strong` 只代表措辞接近，不代表实验支撑了结论。
- 插入依赖 cue 词表，无 cue 的句子不动，只报告。
- 旧式数字标注只有在原库顺序内才能映射；超范围一律报告，不猜测。

## 复现

无第三方依赖，Python ≥ 3.11。`python3 tests/selftest.py` 会真实重跑示例并断言编号连续、标记不粘字、无花括号泄漏、去重计数闭合、`status` 诚实。
