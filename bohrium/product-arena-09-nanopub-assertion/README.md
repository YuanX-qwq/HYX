# nanopub-assertion

把一篇论文拆成**一条条可独立判断真假的断言**，每条绑定最小充分证据片段（含页码与字符区间）、来源元数据与质量检查，并导出可直接被下游程序解析的 nanopublication。

面向「阅读14｜Nanopublication」：拆得细、对得上、追得回、读得懂。只做这一件事，规则全公开，同一份 PDF 重跑结果一致。

## 30 秒上手

```bash
python3 tools/nanopub.py run --case examples/demo/case.json --out examples/demo/out
python3 tests/selftest.py        # 560 项契约检查，退出码 0 = 通过
```

平台运行（输入挂 `/input`，产物写 `/app/output`）：

```bash
python3 tools/nanopub.py run --case /input/case.json --out /app/output
```

## 输入 / 输出

输入：`case.json`（`case_id`、`paper`、可选 `task`）加一份 PDF，或已抽好的 `.txt/.md`。
PDF 文本按 PyMuPDF → pdfminer → pypdf → `pdftotext` 顺序取第一个可用的；没有文本层直接 `refused`，不猜内容、不做 OCR。

输出（`result.json` 的字段定义见 `resources/field_dictionary.md`）：

| 文件 | 内容 |
| --- | --- |
| `result.json` | 契约主结果：paper / nanopublications / counts / conflicts / sources / uncertainty |
| `nanopubs.trig` | TriG 三图结构（assertion / provenance / pubinfo），每条一个 `urn:nanopub:<sha256>` |
| `nanopublications.csv` | 一行一断言，含数值、单位、页码、字符区间，方便表格侧复用 |
| `assertions.jsonl` | 流式入库用 |
| `audit.md` | 人工复核表：断言、关系、页码、引文、置信度、检查码 |

## 一条断言的完整链路

```json
{
  "nanopub_id": "urn:nanopub:16435aa9…07d8",
  "assertion": {
    "text": "An ensemble of these residual nets achieves 3.57% error on the ImageNet test set.",
    "subject": "ensemble of these residual nets",
    "predicate": "achieves",
    "object": "3.57% error on the ImageNet test set",
    "negated": false, "modality": "asserted",
    "conditions": ["on the ImageNet test set"],
    "quantities": [{"value": "3.57", "unit": "%", "surface": "3.57%"}]
  },
  "evidence": {
    "snippet": "An ensemble of these residual nets achieves 3.57% error on the ImageNet test set.",
    "page": 1, "char_span": [2140, 2211], "scope": "sentence",
    "anchors_present": ["ensemble", "residual", "achieves", "3.57"]
  },
  "provenance": {"sha256": "1e0651b6…a93a", "arxiv": "1512.03385", "section": "Abstract"},
  "confidence": {"score": 0.9, "label": "high", "basis": "evidence_anchor_coverage=4/4, scope=sentence, …"},
  "checks": [{"code": "NP-EVIDENCE-OK", "severity": "info", "rule": "R0"}]
}
```

## 方法要点（为什么不是"把段落塞进一个字段"）

- **拆**：句切分区分缩写与句点；再按 `;`、`, and`、`, which`、`，但/而` 拆子句，两侧都必须有动词；无主语、纯引用簇、图注、表格行一律丢弃并计数。
- **对**：锚点 = 主语头 + 动词原形 + 宾语头 + 所有数字；在句内取覆盖全部锚点的最短窗口，再扩到可独立阅读的子句；主语是代词时向前回看两句，标 `cross-sentence`。
- **回**：`nanopub_id` 由「论文 sha256 + 断言文本」哈希得到，同文同句永远同 id；证据带页内偏移，可回到 PDF 原位置核对。
- **读**：TriG 三命名图齐全，CSV/JSONL 双格式，字段受控词表在 `resources/controlled_vocab.json`。

## 实测（两个可复跑的例子）

**示例案例**：ResNet（arXiv 1512.03385）前两页文本，`examples/demo/` → 39 条断言，10 条片段因无主语被丢弃，5 条含高严重级检查，`status=partial`。

**整篇 12 页 PDF**（同一论文，`examples/evidence/`）：144 条断言，32 条片段因无主语被丢弃，跨句证据 2 条，检查命中 `NP-NEGATED 18 / NP-NUM-UNIT 14 / NP-NO-VERB 9 / NP-HEDGED 9 / NP-EVIDENCE-INSUFFICIENT 4 / NP-BROAD 1 / NP-RELATION-DIRECTION 1`，131 条落在 `NP-EVIDENCE-OK`，平均置信度 0.88（上限 0.90）。PDF 本体 819KB 超过单文件 500KB 限制，故只入包指标与其 sha256，同文件可复跑。

数字口径：`assertions` 是导出条数，`skipped_no_subject` 是被丢弃的片段数，二者不混算。

## 诚实边界

- 规则抽取，不是语义理解：约一成断言的主语偏粗或关系落到 `relatedTo`，`checks` 会标出来，`audit.md` 是复核入口。
- 证据匹配是锚点覆盖，不是蕴含判断：引文能支持措辞，不等于能支持推论。
- 数值照抄原文，不重算；`%` 与「层」这类不同单位不判冲突。
- 表格按流式文本读取，单元格可能生成弱断言，靠数字密度与图注规则过滤，没有版面分析。
- 不联网核 DOI/arXiv；`doi` 为空不代表论文没有 DOI。

## 目录

```
SKILL.md                     技能入口说明（何时用、怎么调、边界）
README.md                    本文件
tools/nanopub.py             唯一代码，约 1000 行，标准库
resources/field_dictionary.md 字段字典（下游解析依据）
resources/rules.md           判定规则 S1–S5 / R0–R9
resources/controlled_vocab.json 受控词表
examples/demo/               示例输入与产物（示例，不是正式案例结果）
examples/evidence/           整篇论文运行的指标与审计摘录
tests/selftest.py            契约自检
```
