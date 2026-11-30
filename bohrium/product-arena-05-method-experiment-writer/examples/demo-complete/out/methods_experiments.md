# 方法与实验章节：材料齐全时的成稿（示例）

本章由 method-writer 从 4 份材料生成：[E#] 指向附录 A 的原文行，[D#] 是由材料计算出的量（附录 B）。未确认项见第 7 节。

## 1 方法步骤

按代码执行顺序整理为 [D1] 步，每步写清输入、操作与输出。

1. **build_dataloaders**：按配置构建 ImageNet 训练/验证 dataloader。输入：cfg.data.root, cfg.data.image_size, cfg.data.batch_size；输出：train_loader, val_loader [E1]
2. **build_model**：构建 ResNet-50 分类模型。输入：cfg.model.name, cfg.model.num_classes；输出：model（已迁移到 device） [E2]
3. **train_one_epoch**：跑一个 epoch 的训练循环。输入：model, DataLoader, 优化器, 损失函数, AMP scaler；输出：该 epoch 的平均训练损失 [E3]
4. **evaluate**：在验证集上算 top-1 / top-5。输入：model, val DataLoader, device；输出：top1, top5（百分比） [E4]
5. **main**：读取配置、训练若干 epoch 并保存最优权重。输入：命令行 --config 指向的 YAML；输出：runs/exp1/best.pt 与评测日志 [E5]

## 2 实验设置

硬件：4 x A100 [E6]；软件：PyTorch 2.1.0 [E7]，Python 3.10.13 [E7]，CUDA 12.1 [E7]；随机种子：42 [E8]；重复：3 次 [E9]。

## 3 参数配置

共 [D2] 个参数，全部列于表 1；正文数值与表 1 取自同一批记录，逐项对齐。

训练使用 优化器 sgd [E10]、学习率 0.01 [E11]、batch size 256 samples [E12]、训练轮数 90 epochs [E13]、权重衰减 0.0001 [E14]、动量 0.9 [E15]、模型 resnet50 [E16]、输入尺寸 224 px [E17]。其余参数见表 1，表中每条都带来源行号。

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
| learning_rate | 0.01 | - | optim | configs/train.yaml:12 |
| momentum | 0.9 | - | optim | configs/train.yaml:13 |
| weight_decay | 0.0001 | - | optim | configs/train.yaml:14 |
| warmup_epochs | 5 | epochs | optim | configs/train.yaml:15 |
| epochs | 90 | epochs | train | configs/train.yaml:17 |
| label_smoothing | 0.1 | - | train | configs/train.yaml:18 |
| amp | true | — | train | configs/train.yaml:19 |
| output_dir | runs/exp1 | — | global | configs/train.yaml:21 |
| config | configs/train.yaml | — | cli | code/train.py:99 |
| seed | 42 | - | cli | code/train.py:103 |
| output | runs/exp1 | — | cli | code/train.py:104 |

## 4 数据集与划分

数据集 ImageNet-1k [E18]；版本 ILSVRC2012（2012 年发布，torchvision 自带划分） [E19]；规模 1,281,167 训练 / 50,000 验证 [E20]；划分 训练 0.98 / 验证 0.02 [E21]；预处理 resize 256 后 center crop 224，mean 0.485/0.456/0.406，std 0.229/0.224/0.225 [E22]；用途 训练用 train 子集，评测用 val 子集 [E23]；获取方式 通过 torchvision.datasets.ImageFolder 读取本地目录 [E24]。

## 5 对照实验

- **ResNet-50 (torchvision 预训练权重)**：76.1，预算 90 epoch [E25]
- **ViT-B/16**：77.9，预算 300 epoch [E26]

## 6 复现与限制

```bash
python train.py --config configs/train.yaml --output runs/exp1
```
[E27]

作者已声明的限制：

- 只在 ImageNet 验证，未测其他数据分布与更小分辨率 [E28]
- 训练用 4 卡 A100，单卡复现需要下调 batch size 并重设学习率 [E29]

## 7 待作者确认

材料覆盖了六类要素，无待确认项。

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
| E9 | notes/experiment_notes.md | 38 | - 重复: 每个设置 3 次，报告均值 |
| E10 | configs/train.yaml | 11 | optimizer: sgd |
| E11 | configs/train.yaml | 12 | lr: 0.01 |
| E12 | configs/train.yaml | 7 | batch_size: 256 |
| E13 | configs/train.yaml | 17 | epochs: 90 |
| E14 | configs/train.yaml | 14 | weight_decay: 0.0001 |
| E15 | configs/train.yaml | 13 | momentum: 0.9 |
| E16 | configs/train.yaml | 3 | name: resnet50 |
| E17 | configs/train.yaml | 9 | image_size: 224 |
| E18 | notes/experiment_notes.md | 5 | - 名称: ImageNet-1k |
| E19 | notes/experiment_notes.md | 6 | - 版本: ILSVRC2012（2012 年发布，torchvision 自带划分） |
| E20 | notes/experiment_notes.md | 7 | - 规模: 1,281,167 训练 / 50,000 验证 |
| E21 | notes/experiment_notes.md | 8 | - 划分: 训练 0.98 / 验证 0.02 |
| E22 | notes/experiment_notes.md | 9 | - 预处理: resize 256 后 center crop 224，mean 0.485/0.456/0.406，std 0.229/0.224/0.225 |
| E23 | notes/experiment_notes.md | 10 | - 用途: 训练用 train 子集，评测用 val 子集 |
| E24 | notes/experiment_notes.md | 11 | - 下载: 通过 torchvision.datasets.ImageFolder 读取本地目录 |
| E25 | notes/experiment_notes.md | 21 | - ResNet-50 (torchvision 预训练权重): 76.1 (90 epoch) |
| E26 | notes/experiment_notes.md | 22 | - ViT-B/16: 77.9 (300 epoch) |
| E27 | notes/experiment_notes.md | 33 | python train.py --config configs/train.yaml --output runs/exp1 |
| E28 | notes/experiment_notes.md | 27 | - 只在 ImageNet 验证，未测其他数据分布与更小分辨率 |
| E29 | notes/experiment_notes.md | 28 | - 训练用 4 卡 A100，单卡复现需要下调 batch size 并重设学习率 |

## 附录 B：由材料计算出的量

| 编号 | 取值 | 计算方式 |
| --- | --- | --- |
| D1 | 5 | 代码/笔记中可还原的步骤计数 |
| D2 | 18 | 去重后的参数名计数 |
