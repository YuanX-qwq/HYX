# 笔记材料推荐写法

工具能读自由格式，但按下面的写法写，抽取命中率最高。

```markdown
## 数据集

- 名称: ImageNet-1k
- 版本: ILSVRC2012（2012 年发布）
- 规模: 1,281,167 训练 / 50,000 验证
- 划分: 训练 0.98 / 验证 0.02
- 预处理: resize 256 后 center crop 224，mean 0.485/0.456/0.406，std 0.229/0.224/0.225
- 用途: 训练用 train 子集，评测用 val 子集
- 下载: 通过 ImageFolder 读取本地目录

## 步骤

1. 数据准备: 解压到 /data/imagenet，整理为 train/val 两级目录
2. 训练: 90 epoch，SGD + warmup 5 epoch
3. 评测: 单 crop，报告 top-1 与 top-5

## 基线

- ResNet-50: 76.1 (90 epoch)
- ViT-B/16: 77.9 (300 epoch)

## 环境

- 重复: 每个设置 3 次，报告均值
- GPU: 4 x A100 80GB

## 限制

- 只在 ImageNet 验证，未测其他数据分布
- 单卡复现需要下调 batch size

## 复现

```bash
python train.py --config configs/train.yaml --output runs/exp1
```
```

约定：

1. 分节标题认 `数据集|数据|dataset`、`步骤|流程|steps`、`基线|对照|baseline`、`限制|局限|limitation`、`环境|设置|setup|environment`、`复现|命令|reproduc|command`。
2. 条目用 `- 键: 值`；值里带单位会一并保留。
3. 基线的括号里写预算，例如 `76.1 (90 epoch)`；不写预算会被标 `SW-BASELINE-BUDGET`。
4. 复现命令放进 ```bash 代码块，取第一条为"主命令"。
5. 想强调"这是作者确认的取值而不是配置里的默认值"，就写进笔记；配置与日志冲突时以第 7 节的追问为准。
