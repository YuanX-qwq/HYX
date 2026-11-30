# 方法与实验章节：ImageNet 上的 ResNet-50 训练与评测

本章由 method-writer 从 4 份材料生成：[E#] 指向附录 A 的原文行，[D#] 是由材料计算出的量（附录 B）。未确认项见第 7 节。

## 1 方法步骤

按代码执行顺序整理为 [D1] 步，每步写清输入、操作与输出。

1. **build_dataloaders**：按配置构建 ImageNet 训练/验证 dataloader。输入：cfg.data.root, cfg.data.image_size, cfg.data.batch_size；输出：train_loader, val_loader [E1]
2. **build_model**：构建 ResNet-50 分类模型。输入：cfg.model.name, cfg.model.num_classes；输出：model（已迁移到 device） [E2]
3. **train_one_epoch**：跑一个 epoch 的训练循环。输入：model, DataLoader, 优化器, 损失函数, AMP scaler；输出：该 epoch 的平均训练损失 [E3]
4. **evaluate**：在验证集上算 top-1 / top-5。输入：model, val DataLoader, device；输出：top1, top5（百分比） [E4]
5. **main**：读取配置、训练若干 epoch 并保存最优权重。输入：命令行 --config 指向的 YAML；输出：runs/exp1/best.pt 与评测日志 [E5]

## 2 实验设置

硬件：4 x A100 [E6]；软件：PyTorch 2.1.0 [E7]，Python 3.10.13 [E7]，CUDA 12.1 [E7]；随机种子：42 [E8]。

## 3 参数配置

共 [D2] 个参数，全部列于表 1；正文数值与表 1 取自同一批记录，逐项对齐。

训练使用 优化器 sgd [E9]、学习率 0.1（材料间取值不一致，见第 7 节） [E10]、batch size 256 samples [E11]、训练轮数 90 epochs [E12]、权重衰减 0.0001 [E13]、动量 0.9 [E14]、模型 resnet50 [E15]、输入尺寸 224 px [E16]。其余参数见表 1，表中每条都带来源行号。

表 1：参数表（完整版见 params.csv）

| 参数 | 取值 | 单位 | 作用对象 | 材料:行 |
| --- | --- | --- | --- | --- |
| model | resnet50 | — | model | configs/train.yaml:3 |
| num_classes | 1000 | classes | model | configs/train.yaml:4 |
| data_root | /data/imagenet | — | data | configs/train.yaml:6 |
| batch_size | 256 | samples | data | configs/train.yaml:7 |
| num_workers | 8 | workers | data | configs/train.yaml:8 |
| image_size | 224 | px | data | configs/train.yaml:9 |
| optimizer | sgd | — | optim | configs/train.yaml:11 |
| learning_rate | 0.1 | - | optim | configs/train.yaml:12 |
| momentum | 0.9 | - | optim | configs/train.yaml:13 |
| weight_decay | 0.0001 | - | optim | configs/train.yaml:14 |
| warmup_epochs | 5 | epochs | optim | configs/train.yaml:15 |
| epochs | 90 | epochs | train | configs/train.yaml:17 |
| label_smoothing | 0.1 | - | train | configs/train.yaml:18 |
| amp | true | — | train | configs/train.yaml:19 |
| output_dir | runs/exp1 | — | global | configs/train.yaml:21 |
| config | configs/train.yaml | — | cli | code/train.py:99 |
| seed | — | - | cli | code/train.py:103 |
| output | runs/exp1 | — | cli | code/train.py:104 |

## 4 数据集与划分

数据集 ImageNet-1k [E17]；规模 1,281,167 训练 / 50,000 验证 [E18]；划分 训练 0.98 / 验证 0.02 [E19]；预处理 resize 256 后 center crop 224，mean 0.485/0.456/0.406，std 0.229/0.224/0.225 [E20]；用途 训练用 train 子集，评测用 val 子集 [E21]；获取方式 通过 torchvision.datasets.ImageFolder 读取本地目录 [E22]。
材料未给出：版本，已在第 7 节列为待确认。

## 5 对照实验

- **ResNet-50 (torchvision 预训练权重)**：76.1，未给出训练预算 [E23]
- **ViT-B/16**：77.9，预算 300 epoch [E24]
预算缺失的基线不能直接与本文比较，需作者补齐 epoch 或算力后再下结论。

## 6 复现与限制

```bash
python train.py --config configs/train.yaml --output runs/exp1
```
[E25]

作者已声明的限制：

- 只在 ImageNet 验证，未测其他数据分布与更小分辨率 [E26]
- 训练用 4 卡 A100，单卡复现需要下调 batch size 并重设学习率 [E27]

## 7 待作者确认

| 编号 | 严重级 | 缺口 | 为什么影响复读 | 需要作者回答 |
| --- | --- | --- | --- | --- |
| SW-CONFLICT | high | 参数冲突（learning_rate） | 参数 learning_rate 在不同材料中取值不一致：0.1（configs/train.yaml:12） vs 0.01（logs/run.log:3） | 需要作者确认：两处材料取值不一致时以哪一处为准，并说明另一处是否为调试残留。 |
| SW-PARAM-NO-VALUE | medium | 参数取值（seed） | 参数 seed 在 code/train.py:103 声明为 None，材料未给出实际取值 | 需要作者确认：该参数的实际取值，或说明为何保持默认。 |
| SW-REPEAT-MISSING | medium | 重复次数 | 材料中没有说明每组设置重复几次 | 需要作者确认：每组设置重复几次、报告均值还是单次最好结果。 |
| SW-DATASET-VERSION-MISSING | high | 数据集版本 | 数据集说明缺少 version：数据集版本缺失，复现时可能拿到不同数据 | 需要作者确认：数据集版本或 commit/发布日期；版本不同会导致划分与样本不一致。 |
| SW-BASELINE-BUDGET | medium | 基线预算（ResNet-50 (torchvision 预训练权重)） | 基线 ResNet-50 (torchvision 预训练权重) 只给出 76.1，没有训练预算/epoch，比较不可比 | 需要作者确认：基线的训练 epoch、算力或调参预算；预算不同则比较不可比。 |

## 附录 A：证据位置

| 编号 | 材料 | 行 | 原文 |
| --- | --- | --- | --- |
| E1 | code/train.py | 12 | def build_dataloaders(cfg): |
| E2 | code/train.py | 40 | def build_model(cfg): |
| E3 | code/train.py | 51 | def train_one_epoch(model, loader, optimizer, criterion, scaler, device): |
| E4 | code/train.py | 73 | def evaluate(model, loader, device): |
| E5 | code/train.py | 92 | def main(): |
| E6 | logs/run.log | 2 | 2026-06-01 09:12:02 [INFO] device: GPU: 4 x A100 80GB |
| E7 | logs/run.log | 1 | 2026-06-01 09:12:01 [INFO] env: torch=2.1.0 python=3.10.13 cuda=12.1 |
| E8 | logs/run.log | 3 | 2026-06-01 09:12:03 [INFO] start run: model=resnet50 optimizer=sgd lr=0.01 batch_size=256 seed=42 epochs=90 |
| E9 | configs/train.yaml | 11 | optimizer: sgd |
| E10 | configs/train.yaml | 12 | lr: 0.1 |
| E11 | configs/train.yaml | 7 | batch_size: 256 |
| E12 | configs/train.yaml | 17 | epochs: 90 |
| E13 | configs/train.yaml | 14 | weight_decay: 0.0001 |
| E14 | configs/train.yaml | 13 | momentum: 0.9 |
| E15 | configs/train.yaml | 3 | name: resnet50 |
| E16 | configs/train.yaml | 9 | image_size: 224 |
| E17 | notes/experiment_notes.md | 5 | - 名称: ImageNet-1k |
| E18 | notes/experiment_notes.md | 6 | - 规模: 1,281,167 训练 / 50,000 验证 |
| E19 | notes/experiment_notes.md | 7 | - 划分: 训练 0.98 / 验证 0.02 |
| E20 | notes/experiment_notes.md | 8 | - 预处理: resize 256 后 center crop 224，mean 0.485/0.456/0.406，std 0.229/0.224/0.225 |
| E21 | notes/experiment_notes.md | 9 | - 用途: 训练用 train 子集，评测用 val 子集 |
| E22 | notes/experiment_notes.md | 10 | - 下载: 通过 torchvision.datasets.ImageFolder 读取本地目录 |
| E23 | notes/experiment_notes.md | 20 | - ResNet-50 (torchvision 预训练权重): 76.1 |
| E24 | notes/experiment_notes.md | 21 | - ViT-B/16: 77.9 (300 epoch) |
| E25 | notes/experiment_notes.md | 31 | python train.py --config configs/train.yaml --output runs/exp1 |
| E26 | notes/experiment_notes.md | 25 | - 只在 ImageNet 验证，未测其他数据分布与更小分辨率 |
| E27 | notes/experiment_notes.md | 26 | - 训练用 4 卡 A100，单卡复现需要下调 batch size 并重设学习率 |

## 附录 B：由材料计算出的量

| 编号 | 取值 | 计算方式 |
| --- | --- | --- |
| D1 | 5 | 代码/笔记中可还原的步骤计数 |
| D2 | 18 | 去重后的参数名计数 |
