import os
import argparse
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader
from tqdm import tqdm
import numpy as np

try:
    from deeplabv3plus import DeepLab
except ImportError:
    pass

from datasets import SegmentationDataset


def train(args):
    # 1. 配置设备
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Using device: {device}")

    # 2. 准备数据
    if not os.path.exists(args.data_path):
        print(f"Error: Data path '{args.data_path}' not found!")
        return

    train_dataset = SegmentationDataset(args.data_path, split="train")
    val_dataset = SegmentationDataset(args.data_path, split="valid")

    train_loader = DataLoader(
        train_dataset,
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=4,
        pin_memory=True,
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=2,
        pin_memory=True,
    )

    print(f"Train images: {len(train_dataset)}, Val images: {len(val_dataset)}")

    # 3. 初始化模型
    # 注意：num_classes=2 (背景 + 锈蚀)
    model = DeepLab(num_classes=2, backbone="mobilenet", pretrained=True)
    model.to(device)

    # 4. 优化器和损失函数
    optimizer = optim.Adam(model.parameters(), lr=args.lr)
    # 使用 CrossEntropyLoss，忽略 255 (如果有 ignore_index)
    criterion = nn.CrossEntropyLoss()

    # 5. 训练循环
    best_loss = float("inf")
    save_dir = "runs/deeplab_train"
    os.makedirs(save_dir, exist_ok=True)

    for epoch in range(args.epochs):
        model.train()
        epoch_loss = 0
        pbar = tqdm(train_loader, desc=f"Epoch {epoch+1}/{args.epochs}")

        for images, masks in pbar:
            images = images.to(device)
            masks = masks.to(device)

            optimizer.zero_grad()
            outputs = model(images)

            # CrossEntropyLoss 需要 masks 为 Long 类型，且形状为 (N, H, W)
            loss = criterion(outputs, masks)

            loss.backward()
            optimizer.step()

            epoch_loss += loss.item()
            pbar.set_postfix(loss=loss.item())

        avg_train_loss = epoch_loss / len(train_loader)

        # --- 验证 ---
        model.eval()
        val_loss = 0
        with torch.no_grad():
            for images, masks in val_loader:
                images = images.to(device)
                masks = masks.to(device)
                outputs = model(images)
                loss = criterion(outputs, masks)
                val_loss += loss.item()

        avg_val_loss = val_loss / len(val_loader)
        print(
            f"Epoch {epoch+1} | Train Loss: {avg_train_loss:.4f} | Val Loss: {avg_val_loss:.4f}"
        )

        # 保存最佳模型
        if avg_val_loss < best_loss:
            best_loss = avg_val_loss
            save_path = os.path.join(save_dir, "best.pth")
            # 保存整个 checkpoint 字典，包含 model state
            torch.save({"model": model.state_dict()}, save_path)
            print(f"Model saved to {save_path}")

        # 保存最新的
        torch.save(model.state_dict(), os.path.join(save_dir, "last.pth"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--data_path",
        type=str,
        default="datasets_segmentation",
        help="Path to segmentation dataset",
    )
    parser.add_argument("--epochs", type=int, default=50, help="Number of epochs")
    parser.add_argument("--batch_size", type=int, default=8, help="Batch size")
    parser.add_argument("--lr", type=float, default=1e-4, help="Learning rate")

    args = parser.parse_args()

    # 简单的检查：确保 deeplabv3plus.py 存在
    if not os.path.exists("deeplabv3plus.py"):
        print("警告：当前目录下找不到 deeplabv3plus.py，请确保模型定义文件存在。")

    train(args)
