# 待作者确认（gaps）

| code | severity | item | why | question | source |
| --- | --- | --- | --- | --- | --- |
| SW-HW-MISSING | high | 硬件（GPU 型号与数量） | 材料中没有可核对的硬件信息（GPU 型号） | 需要作者确认：训练与评测使用的 GPU 型号、数量与显存；缺此无法估计算力预算。 | :0 |
| SW-FW-VERSION-MISSING | high | 框架版本 | 材料中没有框架版本（PyTorch/torch） | 需要作者确认：PyTorch（或所用框架）的精确版本号；不同版本默认算子实现不同。 | :0 |
| SW-PY-MISSING | medium | Python 版本 | 材料中没有 Python 版本 | 需要作者确认：Python 版本，以及是否使用虚拟环境/conda 文件。 | :0 |
| SW-CUDA-MISSING | medium | CUDA 版本 | 材料中没有 CUDA 版本 | 需要作者确认：CUDA/cuDNN 版本；影响可复现的算子与混合精度行为。 | :0 |
| SW-SEED-MISSING | high | 随机种子 | 材料中没有随机种子，复跑无法保证同分布 | 需要作者确认：随机种子取值与设置位置（脚本、配置还是命令行），以及是否固定 cudnn.deterministic。 | :0 |
| SW-REPEAT-MISSING | medium | 重复次数 | 材料中没有说明每组设置重复几次 | 需要作者确认：每组设置重复几次、报告均值还是单次最好结果。 | :0 |
| SW-DATASET-MISSING | high | 数据集说明 | 材料中没有数据集说明 | 需要作者确认：数据集名称、版本、规模与获取方式。 | :0 |
| SW-BASELINE-MISSING | medium | 基线结果 | 材料中没有基线或对照结果 | 需要作者确认：对照基线及其在相同数据与指标下的结果。 | :0 |
| SW-CMD-MISSING | high | 复现命令 | 材料中没有可直接执行的复现命令 | 需要作者确认：一条可执行的训练命令（含配置文件路径与输出目录）。 | :0 |
| SW-LIMIT-MISSING | medium | 限制条件 | 材料中没有作者给出的限制条件，本章只能按缺口推导 | 需要作者确认：该方法的失效场景（数据规模、分布偏移、硬件上限）与适用范围。 | :0 |
| SW-STEP-THIN | high | 方法步骤 | 可还原的步骤只有 0 个，不足以覆盖方法流程 | 需要作者确认：完整流程步骤（含数据准备、训练、评测三段）与每步输入输出。 | :0 |
| SW-PAPER-TEXT-ONLY | low | 论文只作核对（paper.pdf） | paper.pdf 只作为核对来源登记，正文参数不从论文散文抽取；参数取值以配置、日志、代码为准 | 需要作者确认：能否提供该论文对应的配置、日志或代码；只有论文正文时，参数取值无法核对。 | :0 |

## 检查码统计

- SW-BASELINE-MISSING: 1
- SW-CMD-MISSING: 1
- SW-CUDA-MISSING: 1
- SW-DATASET-MISSING: 1
- SW-FW-VERSION-MISSING: 1
- SW-HW-MISSING: 1
- SW-LIMIT-MISSING: 1
- SW-PAPER-TEXT-ONLY: 1
- SW-PARAM-ALIGNED: 1
- SW-PY-MISSING: 1
- SW-REPEAT-MISSING: 1
- SW-SEED-MISSING: 1
- SW-STEP-THIN: 1
