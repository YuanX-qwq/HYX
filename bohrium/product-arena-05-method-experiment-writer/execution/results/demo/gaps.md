# 待作者确认（gaps）

| code | severity | item | why | question | source |
| --- | --- | --- | --- | --- | --- |
| SW-CONFLICT | high | 参数冲突（learning_rate） | 参数 learning_rate 在不同材料中取值不一致：0.1（configs/train.yaml:12） vs 0.01（logs/run.log:3） | 需要作者确认：两处材料取值不一致时以哪一处为准，并说明另一处是否为调试残留。 | logs/run.log:3 |
| SW-PARAM-NO-VALUE | medium | 参数取值（seed） | 参数 seed 在 code/train.py:103 声明为 None，材料未给出实际取值 | 需要作者确认：该参数的实际取值，或说明为何保持默认。 | code/train.py:103 |
| SW-REPEAT-MISSING | medium | 重复次数 | 材料中没有说明每组设置重复几次 | 需要作者确认：每组设置重复几次、报告均值还是单次最好结果。 | :0 |
| SW-DATASET-VERSION-MISSING | high | 数据集版本 | 数据集说明缺少 version：数据集版本缺失，复现时可能拿到不同数据 | 需要作者确认：数据集版本或 commit/发布日期；版本不同会导致划分与样本不一致。 | :0 |
| SW-BASELINE-BUDGET | medium | 基线预算（ResNet-50 (torchvision 预训练权重)） | 基线 ResNet-50 (torchvision 预训练权重) 只给出 76.1，没有训练预算/epoch，比较不可比 | 需要作者确认：基线的训练 epoch、算力或调参预算；预算不同则比较不可比。 | notes/experiment_notes.md:20 |

## 检查码统计

- SW-BASELINE-BUDGET: 1
- SW-CONFLICT: 1
- SW-DATASET-VERSION-MISSING: 1
- SW-PARAM-NO-VALUE: 1
- SW-REPEAT-MISSING: 1
