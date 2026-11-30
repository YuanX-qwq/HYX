# Methods from a published PDF

Generated from 1 material files. [E#] resolves to appendix A; [D#] is computed from materials (appendix B). Open items are in section 7.

## 1 Method steps

No recoverable step sequence in the materials (see section 7).

## 2 Experimental setup

Materials give no hardware, version or seed information (see section 7).

## 3 Parameters

[D1] parameters are listed in Table 1; prose and table are rendered from the same records, so they agree by construction.

No checkable training parameters in the materials (see section 7).

Table 1: parameters (full list in params.csv)

| parameter | value | unit | scope | material:line |
| --- | --- | --- | --- | --- |

## 4 Dataset and splits

No dataset description in the materials (see section 7).

## 5 Baselines

No baseline results in the materials (see section 7).

## 6 Reproducibility and limitations

No runnable command in the materials (see section 7).

## 7 Items for author confirmation

| # | severity | gap | why it blocks reuse | question for the author |
| --- | --- | --- | --- | --- |
| SW-HW-MISSING | high | 硬件（GPU 型号与数量） | 材料中没有可核对的硬件信息（GPU 型号） | 需要作者确认：训练与评测使用的 GPU 型号、数量与显存；缺此无法估计算力预算。 |
| SW-FW-VERSION-MISSING | high | 框架版本 | 材料中没有框架版本（PyTorch/torch） | 需要作者确认：PyTorch（或所用框架）的精确版本号；不同版本默认算子实现不同。 |
| SW-PY-MISSING | medium | Python 版本 | 材料中没有 Python 版本 | 需要作者确认：Python 版本，以及是否使用虚拟环境/conda 文件。 |
| SW-CUDA-MISSING | medium | CUDA 版本 | 材料中没有 CUDA 版本 | 需要作者确认：CUDA/cuDNN 版本；影响可复现的算子与混合精度行为。 |
| SW-SEED-MISSING | high | 随机种子 | 材料中没有随机种子，复跑无法保证同分布 | 需要作者确认：随机种子取值与设置位置（脚本、配置还是命令行），以及是否固定 cudnn.deterministic。 |
| SW-REPEAT-MISSING | medium | 重复次数 | 材料中没有说明每组设置重复几次 | 需要作者确认：每组设置重复几次、报告均值还是单次最好结果。 |
| SW-DATASET-MISSING | high | 数据集说明 | 材料中没有数据集说明 | 需要作者确认：数据集名称、版本、规模与获取方式。 |
| SW-BASELINE-MISSING | medium | 基线结果 | 材料中没有基线或对照结果 | 需要作者确认：对照基线及其在相同数据与指标下的结果。 |
| SW-CMD-MISSING | high | 复现命令 | 材料中没有可直接执行的复现命令 | 需要作者确认：一条可执行的训练命令（含配置文件路径与输出目录）。 |
| SW-LIMIT-MISSING | medium | 限制条件 | 材料中没有作者给出的限制条件，本章只能按缺口推导 | 需要作者确认：该方法的失效场景（数据规模、分布偏移、硬件上限）与适用范围。 |
| SW-STEP-THIN | high | 方法步骤 | 可还原的步骤只有 0 个，不足以覆盖方法流程 | 需要作者确认：完整流程步骤（含数据准备、训练、评测三段）与每步输入输出。 |
| SW-PAPER-TEXT-ONLY | low | 论文只作核对（paper.pdf） | paper.pdf 只作为核对来源登记，正文参数不从论文散文抽取；参数取值以配置、日志、代码为准 | 需要作者确认：能否提供该论文对应的配置、日志或代码；只有论文正文时，参数取值无法核对。 |

## Appendix A: evidence locators

| # | material | line | quote |
| --- | --- | --- | --- |

## Appendix B: derived quantities

| # | value | basis |
| --- | --- | --- |
| D1 | 0 | 去重后的参数名计数 |
