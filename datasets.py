import os
import torch
import numpy as np
import random
from torch.utils.data import Dataset
from PIL import Image
import torchvision.transforms as transforms
import torchvision.transforms.functional as TF


class SegmentationDataset(Dataset):
    def __init__(self, data_path, split="train"):
        self.split = split
        self.images_path = os.path.join(data_path, split, "images")
        self.masks_path = os.path.join(data_path, split, "masks")

        if not os.path.exists(self.images_path):
            raise FileNotFoundError(f"Path not found: {self.images_path}")

        self.image_files = [
            f
            for f in os.listdir(self.images_path)
            if f.lower().endswith((".jpg", ".png", ".jpeg"))
        ]
        self.target_size = (256, 256)

        # 归一化参数
        self.mean = [0.485, 0.456, 0.406]
        self.std = [0.229, 0.224, 0.225]

        # 预加载数据
        print(f"[{split}] Loading {len(self.image_files)} images...")
        self.data = []
        for img_name in self.image_files:
            img_p = os.path.join(self.images_path, img_name)
            mask_name = os.path.splitext(img_name)[0] + ".png"
            mask_p = os.path.join(self.masks_path, mask_name)

            if os.path.exists(img_p) and os.path.exists(mask_p):
                # 预读到内存，训练更快
                img = Image.open(img_p).convert("RGB")
                mask = Image.open(mask_p).convert("L")
                # 统一 Resize 防止尺寸不一
                img = img.resize(self.target_size, Image.BILINEAR)
                mask = mask.resize(self.target_size, Image.NEAREST)
                self.data.append((img, mask))

    def __len__(self):
        return len(self.data)

    def __getitem__(self, idx):
        image, mask = self.data[idx]

        # --- 数据增强 (仅训练时) ---
        if self.split == "train":
            # 1. 随机水平翻转
            if random.random() > 0.5:
                image = TF.hflip(image)
                mask = TF.hflip(mask)
            # 2. 随机垂直翻转
            if random.random() > 0.5:
                image = TF.vflip(image)
                mask = TF.vflip(mask)
            # 3. 随机亮度/对比度 (不改 Mask)
            # image = TF.adjust_brightness(image, random.uniform(0.8, 1.2))

        # 转 Tensor
        image = TF.to_tensor(image)
        image = TF.normalize(image, self.mean, self.std)

        mask = np.array(mask)
        mask[mask > 0] = 1  # 二值化
        mask = torch.from_numpy(mask).long()

        return image, mask
