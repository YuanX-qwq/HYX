"""EXAMPLE ONLY: 简化的 ImageNet 训练脚本，用于演示"从代码还原方法步骤"。

真实案例里这份文件由评测平台提供；此处只保留方法骨架，不含数据。
"""
import argparse

import torch
from torch.utils.data import DataLoader
from torchvision import datasets, transforms


def build_dataloaders(cfg):
    """按配置构建 ImageNet 训练/验证 dataloader。

    输入: cfg.data.root, cfg.data.image_size, cfg.data.batch_size
    输出: train_loader, val_loader
    """
    train_tf = transforms.Compose([
        transforms.RandomResizedCrop(cfg["data"]["image_size"]),
        transforms.RandomHorizontalFlip(),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    val_tf = transforms.Compose([
        transforms.Resize(256),
        transforms.CenterCrop(cfg["data"]["image_size"]),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    root = cfg["data"]["root"]
    train_set = datasets.ImageFolder(f"{root}/train", train_tf)
    val_set = datasets.ImageFolder(f"{root}/val", val_tf)
    train_loader = DataLoader(train_set, batch_size=cfg["data"]["batch_size"], shuffle=True,
                              num_workers=cfg["data"]["num_workers"], pin_memory=True)
    val_loader = DataLoader(val_set, batch_size=cfg["data"]["batch_size"], shuffle=False,
                            num_workers=cfg["data"]["num_workers"])
    return train_loader, val_loader


def build_model(cfg):
    """构建 ResNet-50 分类模型。

    输入: cfg.model.name, cfg.model.num_classes
    输出: model（已迁移到 device）
    """
    from torchvision import models
    model = getattr(models, cfg["model"]["name"])(num_classes=cfg["model"]["num_classes"]).cuda()
    return model


def train_one_epoch(model, loader, optimizer, criterion, scaler, device):
    """跑一个 epoch 的训练循环。

    输入: model, DataLoader, 优化器, 损失函数, AMP scaler
    输出: 该 epoch 的平均训练损失
    """
    model.train()
    total, count = 0.0, 0
    for images, targets in loader:
        images, targets = images.to(device), targets.to(device)
        optimizer.zero_grad(set_to_none=True)
        with torch.cuda.amp.autocast(enabled=True):
            logits = model(images)
            loss = criterion(logits, targets)
        scaler.scale(loss).backward()
        scaler.step(optimizer)
        scaler.update()
        total += loss.item() * images.size(0)
        count += images.size(0)
    return total / max(count, 1)


def evaluate(model, loader, device):
    """在验证集上算 top-1 / top-5。

    输入: model, val DataLoader, device
    输出: top1, top5（百分比）
    """
    model.eval()
    correct1 = correct5 = seen = 0
    with torch.no_grad():
        for images, targets in loader:
            images, targets = images.to(device), targets.to(device)
            logits = model(images)
            _, pred = logits.topk(5, dim=1)
            correct1 += (pred[:, 0] == targets).sum().item()
            correct5 += (pred == targets[:, None]).any(dim=1).sum().item()
            seen += targets.size(0)
    return 100.0 * correct1 / seen, 100.0 * correct5 / seen


def main():
    """读取配置、训练若干 epoch 并保存最优权重。

    输入: 命令行 --config 指向的 YAML
    输出: runs/exp1/best.pt 与评测日志
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/train.yaml")
    ap.add_argument("--epochs", type=int, default=90)
    ap.add_argument("--batch-size", type=int, default=256)
    ap.add_argument("--lr", type=float, default=0.1)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--output", default="runs/exp1")
    args = ap.parse_args()
    import yaml
    cfg = yaml.safe_load(open(args.config))
    torch.manual_seed(args.seed) if args.seed is not None else None
    train_loader, val_loader = build_dataloaders(cfg)
    model = build_model(cfg)
    optimizer = torch.optim.SGD(model.parameters(), lr=args.lr,
                                momentum=cfg["optim"]["momentum"],
                                weight_decay=cfg["optim"]["weight_decay"])
    criterion = torch.nn.CrossEntropyLoss(label_smoothing=cfg["train"]["label_smoothing"])
    scaler = torch.cuda.amp.GradScaler()
    best = 0.0
    for epoch in range(1, args.epochs + 1):
        loss = train_one_epoch(model, train_loader, optimizer, criterion, scaler, "cuda")
        top1, top5 = evaluate(model, val_loader, "cuda")
        print(f"epoch={epoch} loss={loss:.4f} acc1={top1:.4f} acc5={top5:.4f}")
        if top1 > best:
            best = top1
            torch.save(model.state_dict(), f"{args.output}/best.pt")
    print(f"best top-1 accuracy={best:.1f}%")


if __name__ == "__main__":
    main()
