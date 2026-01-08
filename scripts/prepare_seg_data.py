import shutil
import os
from pathlib import Path

# 1. 确保源目录和目标目录正确
src_root = Path("datasets_preprocessed")  # 你的预处理数据目录
dst_root = Path("datasets_segmentation")  # 你的训练数据目录

for split in ["train", "valid", "test"]:
    src_img_dir = src_root / split / "images"
    dst_img_dir = dst_root / split / "images"

    # 如果源目录存在，才进行复制
    if src_img_dir.exists():
        dst_img_dir.mkdir(parents=True, exist_ok=True)
        print(f"正在复制 {split} 集图片...")
        count = 0
        for img in src_img_dir.glob("*.*"):
            shutil.copy2(img, dst_img_dir / img.name)
            count += 1
        print(f"完成: {split} 集已复制 {count} 张图片")
    else:
        print(f"警告: 未找到源目录 {src_img_dir}")
