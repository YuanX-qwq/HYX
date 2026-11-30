# Checklist — 引用管理交付前自检

四条主线，逐条给证据，不给"已完成"三个字了事。

## 1. 挂得对（placement）

- [ ] 每条 `results.citations[]` 的 `claim_span` 是**需要来源支撑的那句话**，不是段落末句。
- [ ] 标记落在句内子句结束处（`After-cue-clause`），不能出现 `已有研究[1]表明`、`提升[2]更明显` 这类词中插入。
- [ ] 段末孤立引用已移到论断句，并记为 `moved-from-paragraph-end`。
- [ ] 无 cue 的句子不强行插引用，进入 `uncertainty`。

## 2. 编得顺（numbering）

- [ ] `results.renumbering.numbered` 的编号为 1..N 连续、无重复（`continuous: true`）。
- [ ] 正文标记顺序与阅读顺序一致；压缩区间写作 `1-3`，不是 `1,2,3`。
- [ ] 删除/合并后未引用的条目排在引用条目之后，且仍出现在 `references.md`。
- [ ] 悬空 key 与超范围数字（如 `[12]`）出现在 `uncertainty`，`status` 降为 `partial`。

## 3. 收得净（dedup）

- [ ] 每组 `dedup[]` 都写了 `basis`（`R-DOI` / `R-PREPRINT` / `R-TITLE-NORM` / `R-TITLE-FUZZY` / `R-BILINGUAL`）。
- [ ] 同题不同首作者**拒绝合并**并记录 `R-TITLE-SAME-AUTHOR-DIFF`，解释在 `reason` 里。
- [ ] 合并后保留字段最全者，补字段的来源写在 `field_provenance`。
- [ ] `records_in - merged_keys 总数 == records_out`。

## 4. 对得上（consistency）

- [ ] 每条引用都有 `consistency_checks` 行：`match` + `score` + 词重叠证据串。
- [ ] `mismatch` 行要在报告里点名，不能只统计数量。
- [ ] 元数据问题按 `code` 列出：`DOI_SUSPECT_REGISTRANT`、`YEAR_IMPLAUSIBLE`、`FIELD_*_MISSING`、`PAGES_REVERSED`。
- [ ] 报告明确写"DOI 仅做形态核验，未联网解析"，不得声称在线验证过。

## 5. 交得可用（deliverables）

- [ ] `manuscript_revised.md` 可直接继续编辑，引用标记是 `[n]`，不留 `[@key]`。
- [ ] `references.md` 编号与正文一致；`library_merged.bib` 可被下一轮工具重新解析。
- [ ] `result.json` 通过 `tests/selftest.py` 的全部断言。
