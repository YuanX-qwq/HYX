# EXAMPLE ONLY —— 实验记录（作者笔记，故意留了几处缺口）

## 数据集

- 名称: ImageNet-1k
- 版本: ILSVRC2012（2012 年发布，torchvision 自带划分）
- 规模: 1,281,167 训练 / 50,000 验证
- 划分: 训练 0.98 / 验证 0.02
- 预处理: resize 256 后 center crop 224，mean 0.485/0.456/0.406，std 0.229/0.224/0.225
- 用途: 训练用 train 子集，评测用 val 子集
- 下载: 通过 torchvision.datasets.ImageFolder 读取本地目录

## 步骤

1. 数据准备: 解压 ILSVRC2012 到 /data/imagenet，整理为 train/val 两级目录
2. 训练: 90 epoch，SGD + warmup 5 epoch，AMP 混合精度
3. 评测: 单 crop，报告 top-1 与 top-5

## 基线

- ResNet-50 (torchvision 预训练权重): 76.1 (90 epoch)
- ViT-B/16: 77.9 (300 epoch)


## 限制

- 只在 ImageNet 验证，未测其他数据分布与更小分辨率
- 训练用 4 卡 A100，单卡复现需要下调 batch size 并重设学习率

## 复现

```bash
python train.py --config configs/train.yaml --output runs/exp1
```

## 环境

- 重复: 每个设置 3 次，报告均值
