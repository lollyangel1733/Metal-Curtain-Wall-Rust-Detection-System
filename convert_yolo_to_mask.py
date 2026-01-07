import os
import cv2
import numpy as np
from pathlib import Path


def yolo_to_mask(image_path, label_path, output_mask_path):
    """将单个 YOLO 标注文件转换为分割掩码

    Args:
        image_path: 原始图像路径
        label_path: YOLO 标注文件路径
        output_mask_path: 输出掩码保存路径
    """
    # 读取图像获取尺寸
    image = cv2.imread(str(image_path))
    if image is None:
        print(f"Warning: 无法读取图像 {image_path}")
        return
    h, w = image.shape[:2]

    # 创建空白掩码 (0=背景, 1=锈蚀)
    mask = np.zeros((h, w), dtype=np.uint8)

    # 读取 YOLO 标注
    if os.path.exists(label_path):
        with open(label_path, "r") as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) < 5:
                    continue
                class_id, x_center, y_center, width, height = map(float, parts[:5])

                # YOLO 格式转像素坐标
                x_center *= w
                y_center *= h
                width *= w
                height *= h

                x1 = int(max(0, x_center - width / 2))
                y1 = int(max(0, y_center - height / 2))
                x2 = int(min(w, x_center + width / 2))
                y2 = int(min(h, y_center + height / 2))

                # 在掩码上填充矩形区域
                mask[y1:y2, x1:x2] = 1

    # 保存掩码
    cv2.imwrite(str(output_mask_path), mask)

    # 打印统计信息
    unique_vals = np.unique(mask)
    rust_pixels = np.sum(mask == 1)
    print(f"掩码 {output_mask_path}: 像素值={unique_vals}, 锈蚀像素={rust_pixels}")


def create_visual_mask(mask, output_path):
    """创建彩色可视化掩码用于检查

    Args:
        mask: 二值掩码数组
        output_path: 可视化掩码保存路径
    """
    # 将掩码转换为3通道彩色图像
    visual_mask = np.zeros((mask.shape[0], mask.shape[1], 3), dtype=np.uint8)
    # 锈蚀区域设为红色
    visual_mask[mask == 1] = [0, 0, 255]  # BGR格式的红色
    cv2.imwrite(output_path, visual_mask)


def overlay_mask_on_image(image, mask, output_path):
    """将掩码叠加到原图上

    Args:
        image: 原始图像
        mask: 二值掩码
        output_path: 叠加图像保存路径
    """
    overlay = image.copy()
    overlay[mask == 1] = [0, 0, 255]  # 红色
    result = cv2.addWeighted(image, 0.7, overlay, 0.3, 0)
    cv2.imwrite(output_path, result)


def convert_dataset(images_dir, labels_dir, masks_output_dir, create_visual=False):
    """批量转换整个数据集

    Args:
        images_dir: 图像目录
        labels_dir: 标注目录
        masks_output_dir: 掩码输出目录
        create_visual: 是否创建可视化文件
    """
    images_path = Path(images_dir)
    labels_path = Path(labels_dir)
    masks_path = Path(masks_output_dir)

    # 创建输出目录
    masks_path.mkdir(parents=True, exist_ok=True)

    if create_visual:
        visual_dir = masks_path.parent / "visual"
        overlay_dir = masks_path.parent / "overlay"
        visual_dir.mkdir(exist_ok=True)
        overlay_dir.mkdir(exist_ok=True)

    converted = 0
    for image_file in images_path.glob("*.jpg"):
        # 对应的标注文件
        label_file = image_file.stem + ".txt"
        label_path = labels_path / label_file

        # 输出掩码文件
        mask_file = image_file.stem + ".png"
        mask_path = masks_path / mask_file

        # 转换
        image = cv2.imread(str(image_file))
        yolo_to_mask(image_file, label_path, mask_path)

        # 创建可视化
        if create_visual and image is not None:
            mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)

            # 彩色掩码
            visual_path = visual_dir / mask_file
            create_visual_mask(mask, visual_path)

            # 叠加图像
            overlay_path = overlay_dir / image_file.name
            overlay_mask_on_image(image, mask, overlay_path)

        converted += 1

    print(f"转换完成：{converted} 个图像")
    print(f"掩码保存在：{masks_path}")
    if create_visual:
        print(f"可视化文件保存在：{visual_dir} 和 {overlay_dir}")


if __name__ == "__main__":
    # 转换测试集
    convert_dataset(
        images_dir="datasets_preprocessed/test/images",
        labels_dir="datasets_preprocessed/test/labels",
        masks_output_dir="datasets_segmentation/test/masks",
        create_visual=True,  # 创建可视化文件便于检查
    )

    # 转换训练集（如果需要）
    convert_dataset(
        images_dir="datasets_preprocessed/train/images",
        labels_dir="datasets_preprocessed/train/labels",
        masks_output_dir="datasets_segmentation/train/masks",
        create_visual=False,
    )

    # 转换验证集
    convert_dataset(
        images_dir="datasets_preprocessed/valid/images",
        labels_dir="datasets_preprocessed/valid/labels",
        masks_output_dir="datasets_segmentation/valid/masks",
        create_visual=False,
    )
