# method-experiment-writer

把训练的配置、代码、日志、笔记整理成**能照着复跑**的方法与实验章节。正文里每个数字都带 `[E#]` 指向材料的具体行；材料没给的，进"待作者确认"，不补。

面向「写作09｜方法与实验章节写作」，聚焦"参数与条件对齐"这一件事：写得全、写得准、做得着、说得住。

## 30 秒

```bash
python3 tools/method_writer.py run --case examples/demo/case.json --out examples/demo/out
python3 tests/selftest.py        # 197 项契约检查
```

平台运行：`python3 tools/method_writer.py run --case /input/case.json --out /app/output`。

## 输出

| 文件 | 内容 |
| --- | --- |
| `methods_experiments.md` | 七节：步骤 / 设置 / 参数 / 数据集 / 对照 / 复现与限制 / 待作者确认 + 证据附录 |
| `params.csv` | 一行一条参数记录（canonical 名、原键名、取值、单位、作用对象、文件、行号） |
| `evidence.jsonl` | `[E#]` → 文件、行、原文 |
| `gaps.md` | 缺口与冲突清单：检查码、严重级、为什么影响复现、要作者回答什么 |
| `result.json` | 契约主结果，字段见 `resources/field_dictionary.md` |

## 一条断言长什么样

```markdown
训练使用 优化器 sgd [E9]、学习率 0.1（材料间取值不一致，见第 7 节） [E10]、batch size 256 samples [E11]…

| 参数 | 取值 | 单位 | 作用对象 | 材料:行 |
| learning_rate | 0.1 | - | optim | configs/train.yaml:12 |

| SW-CONFLICT | high | 参数冲突（learning_rate） |
  参数 learning_rate 在不同材料中取值不一致：0.1（configs/train.yaml:12） vs 0.01（logs/run.log:3） |
  需要作者确认：两处取值不一致时以哪一处为准，并说明另一处是否为调试残留。
```

## 三次真实运行（可复跑）

| 材料 | 结果 | 数字 |
| --- | --- | --- |
| `examples/demo/` 材料不全（config + code + log + notes） | `partial` | 5 步、27 条参数记录（18 个去重参数）、27 条证据、**1 个冲突**（lr 0.1 vs 0.01）、5 个缺口（2 high / 3 medium） |
| `examples/demo-complete/` 同一套材料补齐版本/预算/重复并让 lr 一致 | `success` | 5 步、18 个参数、29 条证据、0 冲突、0 缺口 |
| 12 页论文 PDF（arXiv 1512.03385，只作核对来源） | `partial` | 1 份材料 59,447 字符、0 条参数（**论文散文不抽参数**）、12 个缺口、0.46 s |

这三组数字由 `tests/selftest.py` 与 `examples/evidence/` 复算得出，不是估计值。示例材料标了 EXAMPLE ONLY，不是平台正式案例。

## 设计上的三个取舍

1. **论文 PDF 只作核对来源，不抽参数。** 在 12 页 ResNet PDF 上试过直接抽 `n=18`、`size=224`，会得到"we_further_explore_n = 18"这类垃圾行；参数取值必须来自配置、日志、代码，这是本题"写得准"的前提。代价是只有 PDF 时成稿以缺口为主——这是诚实的部分结果，而不是凑满一节。
2. **冲突不自动择一。** 配置与日志不一致时正文两侧都标，进第 7 节。作者说"以日志为准"之前，工具没有依据判断哪个是调试残留。
3. **正文与参数表同源。** 两者都由同一批记录渲染，所以"正文数值与表格不一致"在结构上不可能发生；`alignment` 字段写明这一口径，避免把它当成独立校验的成果。

## 边界

- 规则抽取，不是语义理解：函数顺序 ≠ 真实实验顺序，作者改过流程需在 docstring/笔记写明。
- 不联网核版本、不跑训练、不重算指标；日志里的 best top-1 原样引用。
- 中文/英文成稿都支持，但句式固定，适合当底稿再润色。
- 基线的可比性只到"预算是否写明"，不判断调参公平性。
- 扫描版 PDF 无文本层时标记 `SW-PDF-NO-TEXT`，不 OCR、不猜。

## 目录

```
SKILL.md                        技能入口：何时用、怎么调、异常处置
README.md                       本文件
tools/method_writer.py          唯一代码（约 1300 行，标准库）
resources/field_dictionary.md   result.json 字段与不变式
resources/rules.md              抽取规则 R1–R9、检查码、状态判定
resources/element_checklist.md  六类要素清单与判据
resources/notes_template.md     笔记材料写法与约定
examples/demo/                  partial 示例（含真实冲突）
examples/demo-complete/         success 示例
examples/evidence/              运行指标与 PDF 材料记录
tests/selftest.py               契约自检（197 项）
```
