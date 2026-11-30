# Field dictionary — nanopub-assertion v1.0

每个字段写清类型、含义、来源和边界。下游程序按本表解析 `result.json`，不需要人工清洗。

## 顶层

| 字段 | 类型 | 含义 | 边界 |
| --- | --- | --- | --- |
| `case_id` | string | 输入案例标识，取自 `case.json` | 缺失时用论文文件名 |
| `task_id` | string | 赛题标识 | 默认 `product-arena-09-0e8befd4` |
| `status` | enum | `success` / `partial` / `refused` | 出现阻断性检查、证据缺失或无 DOI/arXiv 时必为 `partial` |
| `results` | object | 主结果，见下 | — |
| `sources` | array | 证据定位行 `{source_id, locator, locator_type, quote, note}` | `locator_type` 取 `file` 或 `page+offset` |
| `uncertainty` | array | `{claim, reason, action_required}`，无法判断与被拒项 | 可以为空数组，不可缺字段 |
| `changes` | array | 本次自动处理动作 | 记录拆解与证据绑定数量 |
| `artifacts` | array | 导出文件清单 `{name, path, kind}` | 相对输出目录 |
| `metadata` | object | 技能名、版本、生成时间、PDF 后端、规则文件 | `attempts` 记录失败的后端 |

## results.paper

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `title` / `authors[]` | string / array | 首页文本推断，可能为空；不做外部检索 |
| `year` | int | 首页出现的最近年份，0 表示未找到 |
| `doi` / `arxiv` | string | 正则从首页提取，未联网核验 |
| `venue` | string | 会议/期刊线索，可能为空 |
| `sha256` | string | 源文件哈希，溯源主键 |
| `pages` / `file` | int / string | 页数与文件名 |

## results.nanopublications[]

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `nanopub_id` | URI | `urn:nanopub:<sha256(paper_sha|assertion_text)>`，同文同句稳定复现 |
| `assertion_id` | URI | `nanopub_id + "#assertion"`，TriG 中的断言图节点 |
| `assertion.text` | string | 单条断言原文，空白归一化，仍是一句/一个子句 |
| `assertion.subject` | string | 主语短语；代词主语保留，证据会跨句回指 |
| `assertion.predicate` | enum | 受控关系，见 `controlled_vocab.json` |
| `assertion.object` | string | 宾语/结果短语，保留限定语 |
| `assertion.negated` | bool | 是否含否定 |
| `assertion.modality` | enum | `asserted` / `tentative`（may、suggest、可能…） |
| `assertion.conditions[]` | array | 地点、数据集、设置等限定条件 |
| `assertion.quantities[]` | array | `{value, unit, surface}`，按原文抄录 |
| `assertion.universal_quantifier` | bool | all/every/所有 等全称量词 |
| `evidence.snippet` | string | 逐字引文，可在原文按空白归一后检索到 |
| `evidence.page` | int | 1 起页码 |
| `evidence.char_span` | [int,int] | 在去连字后的全文流中的字符区间 |
| `evidence.offset_in_page` | int | 起点的页内原始字符偏移 |
| `evidence.scope` | enum | `sentence` / `cross-sentence`（回指前句） |
| `evidence.anchors_present[]` / `anchors_missing[]` | array | 主语头、动词、宾语头、数字是否落在引文中 |
| `provenance.*` | object | 论文、哈希、作者、年份、DOI/arXiv、章节、页码 |
| `confidence.score` | float | 0.05–0.90，启发式评分，不是概率 |
| `confidence.basis` | string | 评分因子明文，便于复核 |
| `checks[]` | array | `{code, severity, rule, detail}`；`rule` 对应 `rules.md` |

## results.counts

`assertions`、`duplicates_skipped`、`skipped_no_subject`、`sections_used[]`、
`with_high_severity_check`、`conflict_groups`、`unsupported`、`pages`。

## 导出

- `nanopubs.trig`：每个 nanopublication 三个命名图（assertion / provenance / pubinfo），
  `np:hasAssertion`、`np:hasProvenance`、`np:hasPublicationInfo` 齐备。
- `nanopublications.csv`：一行一断言，含 `value`/`unit`/`page`/`char_start`/`char_end`。
- `assertions.jsonl`：`nanopub_id` + `assertion` + `evidence`，适合流式入库。
- `audit.md`：人工复核表，含检查码与冲突段。

## 不变式（selftest 断言）

1. 每个 `nanopub_id` 唯一，且出现在 TriG 中。
2. 每条 `evidence.snippet` 归一化后必须能在原文流中逐字命中。
3. `char_span` 有序，`page ≥ 1`，`scope` 有值。
4. `confidence.basis` 非空，`checks` 至少一条（全通过时记 `NP-EVIDENCE-OK`）。
5. CSV 行数 == 断言数；TriG 三个链接计数 == 断言数。

