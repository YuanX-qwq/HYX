# 抽取与检查规则

## 一、抽取

| 编号 | 规则 |
| --- | --- |
| R1 | 键名归一：小写、`-`→`_`、去掉 `train./val./test./optim./model./data.` 前缀并把前缀记为作用对象；同义词表覆盖 `lr`、`bs`、`wd`、`epoch`、`arch` 等。 |
| R2 | 单位：由参数字典给出（`learning_rate` 无量纲、`batch_size`=samples、`epochs`=epochs、`image_size`=px、`num_workers`=workers）；材料里写明的单位优先。 |
| R3 | 配置：YAML 按缩进还原点号路径并保留行号；JSON 先展平再用键名回找行号；`toml/cfg/ini` 走 YAML 同一套行扫描。 |
| R4 | 代码：`add_argument` 的 `default` 成为参数（`None` 记为未给出取值，`无 default` 记为依赖命令行）；顶层 `def` 按出现顺序成为步骤。 |
| R5 | 步骤的输入输出优先取 docstring 里以"输入/输出/input/output/returns"开头的行；缺失时用函数参数与 `return` 表达式兜底。 |
| R6 | 日志：`key=value` 收参数（排除 `loss/acc/step/epoch/...` 噪声键）；`torch/python/cuda/cudnn/numpy` 版本、GPU 型号、`seed`、`best top-1` 单独成事实。 |
| R7 | 笔记：按 `##` 分节，节名认"数据集/步骤/基线/限制/复现/环境"及英文对应词；节内 `- 键: 值` 按节解释；行内代码块成为复现命令。 |
| R8 | PDF：只读文本层作为核对来源并登记 sha256；**不从论文散文抽参数**，避免把"n=18"当作配置。无文本层则报 `SW-PDF-NO-TEXT`。 |
| R9 | 笔记里未分节的 `键: 数字` 只有在键是 ASCII 标识符时才收为参数，避免把中文叙述句当参数。 |

## 二、检查

| 码 | 严重级 | 触发条件 | 为什么重要 |
| --- | --- | --- | --- |
| `SW-STEP-THIN` | high | 可还原步骤 < 3 | 方法流程不成立 |
| `SW-STEP-NO-IO` | low | 步骤缺输入或输出 | 读者无法按步执行 |
| `SW-HW-MISSING` | high | 无 GPU 型号 | 算力预算不可估 |
| `SW-FW-VERSION-MISSING` | high | 无 PyTorch 版本 | 算子行为随版本变 |
| `SW-PY-MISSING` | medium | 无 Python 版本 | 环境不可重建 |
| `SW-CUDA-MISSING` | medium | 无 CUDA 版本 | 混合精度/算子差异 |
| `SW-SEED-MISSING` | high | 无随机种子 | 复跑不可比 |
| `SW-SEED-ORPHAN` | medium | 有 seed 但未见于运行日志 | 可能只在调试时设置 |
| `SW-REPEAT-MISSING` | medium | 无重复次数 | 单次结果无法判断波动 |
| `SW-CONFLICT` | high | 同一参数跨文件取值不同 | 复现时不知道用哪个 |
| `SW-PARAM-NO-VALUE` | medium | 参数声明为 `None` | 实际取值缺失 |
| `SW-PARAM-NO-DEFAULT` | low | 命令行参数无默认值 | 取值取决于命令 |
| `SW-UNIT-MISSING` | low | 数值参数无单位 | 量纲不明 |
| `SW-DATASET-MISSING` | high | 无数据集说明 | 数据不可追溯 |
| `SW-DATASET-VERSION-MISSING` | high | 无版本/发布标识 | 划分与样本可能不同 |
| `SW-DATASET-SIZE-MISSING` | medium | 无样本数 | 无法核对训练量 |
| `SW-DATASET-SPLIT-MISSING` | high | 无划分 | 训练/验证/测试混用 |
| `SW-DATASET-PREP-MISSING` | medium | 无预处理/增广 | 结果不可比 |
| `SW-SPLIT-SUM` | high | 比例之和偏离 1 超过 0.02 | 划分自相矛盾 |
| `SW-BASELINE-MISSING` | medium | 无基线 | 无法比较 |
| `SW-BASELINE-BUDGET` | medium | 基线无预算 | 比较不公平 |
| `SW-CMD-MISSING` | high | 无复现命令 | 读者无法启动 |
| `SW-LIMIT-MISSING` | medium | 作者未给限制 | 只有缺口推导，非作者判断 |
| `SW-NO-MATERIAL` | high | 找不到任何材料 | 只能拒绝 |
| `SW-PDF-NO-TEXT` | high | PDF 无文本层 | 该文件贡献为零 |
| `SW-PAPER-TEXT-ONLY` | low | 只有论文 PDF | 参数无法核对 |

info 级：`SW-PARAM-ALIGNED`（跨材料取值一致），用于在报告里给出正向证据，不参与状态判定。

## 三、状态

- 任一 high 缺口或任一冲突 → `partial`；
- 只有 medium/low → 仍可 `success`（成稿可用，但第 7 节不为空）；
- 无材料 → `refused`；case 文件不存在 → `failed`。
