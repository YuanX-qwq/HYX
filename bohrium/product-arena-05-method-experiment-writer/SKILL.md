---
name: method-experiment-writer
description: 把散落的训练配置、代码、运行日志与实验笔记整理成可复跑的方法与实验章节：抽取步骤/设置/参数/数据集/对照/复现条件，每个数字绑定来源行号，参数冲突与材料缺口显式列出待作者确认。用于 方法与实验章节写作、Methods/Experiments 生成、参数表与正文对齐、复现清单、材料缺口追问；不写引言与摘要，不做文献综述。
version: 1.0.0
metadata:
  entrypoint: tools/method_writer.py
  runtime: python3.11+（纯标准库；读 PDF 需要 pymupdf/pypdf/pdftotext 之一）
  output_contract: resources/field_dictionary.md
  rules: resources/rules.md
  checklist: resources/element_checklist.md
---

# method-experiment-writer

从材料写成章节，而不是从想象写成章节。工具只搬运材料里出现过的取值：正文里每个数字都带 `[E#]`，指向附录 A 的 `文件:行` 与原文；工具算出来的量（步骤数、参数个数）标 `[D#]`，附录 B 说明算法。材料没给的，不补，进第 7 节"待作者确认"。

## 什么时候用

- 手上有一份训练的 `config.yaml`/`config.json`、训练脚本、`run.log`、若干实验笔记，要写成方法与实验章节。
- 已有章节草稿但参数和配置对不上，需要逐条核对来源并列出冲突。
- 审稿/复现前自查：硬件、版本、种子、重复次数、数据集版本、划分、基线预算是否写全。

不适用：纯文献综述、引言/摘要写作、没有实验材料只有想法的章节。

## 输入

`case.json`：`case_id`、可选 `title`、`language`（`zh`/`en`）、`materials`（相对路径列表；省略则扫描 case 目录与 `/input`）。

材料支持：

| 类型 | 扩展名 | 抽取内容 |
| --- | --- | --- |
| 配置 | `.yaml/.yml/.json/.toml/.cfg/.ini` | 全部键值，键名转 canonical，带行号 |
| 代码 | `.py` | `argparse` 默认值；顶层函数按顺序成步骤，docstring 里的"输入/输出"直接采用 |
| 日志 | `.log/.out` | `key=value`、`torch/python/cuda` 版本、GPU 型号、seed、best top-1 |
| 笔记 | `.md/.txt` | `## 数据集/步骤/基线/限制/复现/环境` 分节下的 `- 键: 值`、代码块命令 |
| 表格 | `.csv/.tsv` | `name/value/unit` 列 |
| 论文 | `.pdf` | 只登记为核对来源，不从散文抽参数（散文里的"n=18"不是配置） |

笔记的写法建议见 `resources/notes_template.md`，但工具对自由格式也有容错：分节标题认中英文关键词，条目认 `- 键: 值`。

## 运行

```bash
python3 tools/method_writer.py run --case /input/case.json --out /app/output
python3 tools/method_writer.py text --case examples/demo/case.json --out /tmp/mw
python3 tests/selftest.py            # 197 项契约检查，退出码 0 = 通过
```

输出（`/app/output`）：

| 文件 | 内容 |
| --- | --- |
| `methods_experiments.md` | 七节成稿：步骤 / 设置 / 参数 / 数据集 / 对照 / 复现与限制 / 待作者确认，附证据位置与推导量 |
| `params.csv` | 一行一条参数记录，含 canonical 名、原键名、取值、单位、作用对象、来源文件、行号 |
| `evidence.jsonl` | `[E#]` 的解析表：文件、行、原文 |
| `gaps.md` | 缺口与冲突清单，带检查码、严重级、追问 |
| `result.json` | 契约主结果（字段见 `resources/field_dictionary.md`） |

`status` 只有四种：`success`（六类要素齐全且无冲突）、`partial`（有 high/medium 缺口或冲突，成稿仍可用）、`refused`（找不到可读材料，不生成成稿）、`failed`（case 文件缺失）。

## 方法

1. **规范化**：`train.lr`、`--learning-rate`、`lr` 归一到 `learning_rate`，作用对象记 `train`；单位由参数字典给出（`batch_size`→samples、`epochs`→epochs、`image_size`→px）。
2. **步骤**：解析顶层函数，按出现顺序编号；docstring 里的"输入:"/"输出:"直接成为每步的输入输出；无 docstring 时用签名与 `return` 兜底。
3. **参数**：配置全部键值、`argparse` 默认值、日志中的 `key=value`、笔记条目、参数表，四路合并；每条保留自己的来源行。
4. **冲突**：同一 canonical 参数在不同文件里取值不同 → `SW-CONFLICT`（high），正文标注"材料间取值不一致"，不擅自选一个。
5. **缺口**：按六类要素清单逐项检查（见 `resources/element_checklist.md`），每项缺口带检查码、为什么影响复现、要作者回答什么。
6. **成稿**：模板渲染，数值只从记录里取；正文与表 1 同源，因此天然对齐。
7. **自检**：`tests/selftest.py` 重新跑 demo，校验每个 `[E#]` 可解析、引文与来源行一致、每个数字都带来源标记、CSV 与元素一致、冲突被报出、缺口被报出、两次运行字节级一致、空目录返回 `refused`。

## 判定规则（摘要）

完整表见 `resources/rules.md`。检查码前缀 `SW-`：

- 结构：`SW-STEP-THIN`、`SW-STEP-NO-IO`
- 设置：`SW-HW-MISSING`、`SW-FW-VERSION-MISSING`、`SW-PY-MISSING`、`SW-CUDA-MISSING`、`SW-SEED-MISSING`、`SW-REPEAT-MISSING`
- 参数：`SW-CONFLICT`、`SW-PARAM-NO-VALUE`、`SW-PARAM-NO-DEFAULT`、`SW-UNIT-MISSING`
- 数据：`SW-DATASET-MISSING/VERSION/SIZE/SPLIT/PREP`、`SW-SPLIT-SUM`
- 对照：`SW-BASELINE-MISSING`、`SW-BASELINE-BUDGET`
- 复现：`SW-CMD-MISSING`、`SW-LIMIT-MISSING`
- 材料：`SW-NO-MATERIAL`、`SW-PDF-NO-TEXT`、`SW-PAPER-TEXT-ONLY`

## 边界（诚实口径）

- 规则抽取，不是语义理解：函数顺序不等于真实实验顺序，作者改过流程时需要在 docstring 或笔记里写清顺序。
- 只认结构化的取值来源。论文正文里的数字不进参数表，避免把"我们试过 18 层"写成配置。
- 不联网核版本、不跑训练、不重算指标；日志里的 best top-1 原样引用，工具不判断它是否可信。
- 中文与英文成稿都支持，但模板句式固定，适合当底稿再润色，不替代作者的行文。
- 基线与本文的可比性只做到"预算是否写明"这一层，不判断调参公平性。

## 异常处置

| 情况 | 行为 |
| --- | --- |
| 找不到任何材料 | `status=refused`，`gaps` 给出 `SW-NO-MATERIAL`，不写成稿 |
| 扫描版 PDF（无文本层） | 该文件标记 `SW-PDF-NO-TEXT`（high），其余材料照常使用 |
| 只有论文 PDF | 参数不抽，`SW-PAPER-TEXT-ONLY`，成稿以缺口为主，`status=partial` |
| 参数两处不一致 | `SW-CONFLICT`，正文两侧都标，进第 7 节 |
| 划分比例之和不为 1 | `SW-SPLIT-SUM`，原文照录并标注 |
| 配置里 `default: None` | `SW-PARAM-NO-VALUE`，正文写"未给出取值"而不是猜 |

## 目录

```
SKILL.md                        本文件
tools/method_writer.py          唯一代码（约 1300 行，标准库）
resources/field_dictionary.md   result.json 字段字典
resources/rules.md              抽取与检查规则 R1–R12
resources/element_checklist.md  六类要素清单与判定口径
resources/notes_template.md     笔记材料的推荐写法
examples/demo/                  材料不全的示例（partial，故意留冲突）
examples/demo-complete/         材料齐全的示例（success）
examples/evidence/              真实运行的指标与 PDF 材料运行记录
tests/selftest.py               契约自检
```
