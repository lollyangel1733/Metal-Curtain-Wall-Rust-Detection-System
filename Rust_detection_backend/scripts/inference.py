import argparse
import json
import os
import sys
import base64
import cv2
import numpy as np
import time
import torch
import torch.nn.functional as F
from torchvision import transforms

# 尝试导入 YOLO
try:
    from ultralytics import YOLO
except ImportError:
    YOLO = None

# 尝试导入 DeepLab (假设 deeplabv3plus.py 在同一目录下或 PYTHONPATH 中)
# 你需要确保 deeplabv3plus.py 在 scripts 目录或能被引用到
try:
    from deeplabv3plus import DeepLab
except ImportError:
    DeepLab = None


# =========================================================
#  锈蚀深度分析模块 — 区分锈蚀(corrosion)与锈斑(stain)
#  基于 HSV 颜色空间与纹理特征进行二次分类
# =========================================================

# 严重程度权重
_SEVERITY_WEIGHTS = {"light": 1.0, "moderate": 2.0, "severe": 3.0}

# 维修成本参考 (CNY/m²)
_REPAIR_COST_TABLE = {
    "light": {"min": 80, "max": 200},
    "moderate": {"min": 200, "max": 500},
    "severe": {"min": 500, "max": 1200},
}

# 维修工期参考 (天/100m²)
_REPAIR_DAYS_TABLE = {
    "light": {"min": 1, "max": 2},
    "moderate": {"min": 2, "max": 5},
    "severe": {"min": 5, "max": 10},
}


def _classify_region(img_bgr, mask_region):
    """
    对单个检测区域进行二次分析：
    1. 判断类型：corrosion（锈蚀/锈坑，深色氧化，影响安全）
                 vs stain（锈斑/水渍，浅色痕迹，影响美观）
    2. 判断严重程度：light / moderate / severe

    方法：
    - 将区域转换到 HSV 颜色空间
    - 锈蚀区域通常具有低饱和度、低明度（深褐色/黑色氧化）
    - 锈斑区域通常具有较高饱和度、较高明度（橙黄色水渍痕迹）
    - 纹理粗糙度通过 Laplacian 方差衡量
    """
    # 提取 ROI 像素
    roi_pixels = img_bgr[mask_region > 0]
    if len(roi_pixels) == 0:
        return "stain", "light"

    hsv_pixels = cv2.cvtColor(
        roi_pixels.reshape(-1, 1, 3), cv2.COLOR_BGR2HSV
    ).reshape(-1, 3)

    mean_h = float(np.mean(hsv_pixels[:, 0]))
    mean_s = float(np.mean(hsv_pixels[:, 1]))
    mean_v = float(np.mean(hsv_pixels[:, 2]))

    # 纹理粗糙度：Laplacian 方差（仅对有效区域）
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    laplacian = cv2.Laplacian(gray, cv2.CV_64F)
    texture_var = float(np.var(laplacian[mask_region > 0])) if np.sum(mask_region) > 0 else 0.0

    # --- 类型判断 ---
    # 锈蚀(corrosion)：深色氧化层，低明度 + 高纹理粗糙度
    # 锈斑(stain)：浅色水渍/流淌痕迹，较高明度 + 低纹理
    is_corrosion = False
    if mean_v < 120 and texture_var > 500:
        is_corrosion = True
    elif mean_v < 80:
        is_corrosion = True
    elif mean_s < 60 and mean_v < 150 and texture_var > 300:
        is_corrosion = True

    region_type = "corrosion" if is_corrosion else "stain"

    # --- 严重程度判断 ---
    # 综合颜色深度和纹理粗糙度
    severity_score = 0.0
    # 明度越低越严重 (0-255 -> 归一化到 0-1，取反)
    severity_score += (1.0 - mean_v / 255.0) * 0.5
    # 纹理越粗糙越严重 (归一化，上限 2000)
    severity_score += min(texture_var / 2000.0, 1.0) * 0.3
    # 饱和度低（灰化/严重氧化）加分
    severity_score += (1.0 - mean_s / 255.0) * 0.2

    if severity_score > 0.6:
        severity = "severe"
    elif severity_score > 0.35:
        severity = "moderate"
    else:
        severity = "light"

    return region_type, severity


def _analyze_rust_regions(img_bgr, contours, mask_clean):
    """
    对所有检测到的锈蚀区域进行二次分析，返回 rust_analysis 字典。
    """
    h, w = img_bgr.shape[:2]
    total_pixels = h * w

    corrosion_count = 0
    stain_count = 0
    corrosion_pixel_sum = 0
    stain_pixel_sum = 0
    weighted_pixel_sum = 0.0
    severity_dist = {"light": 0, "moderate": 0, "severe": 0}
    max_severity = "light"
    severity_order = {"light": 0, "moderate": 1, "severe": 2}

    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < 50:
            continue

        # 为该轮廓创建单独的 mask
        region_mask = np.zeros((h, w), dtype=np.uint8)
        cv2.drawContours(region_mask, [cnt], -1, 255, -1)

        region_type, severity = _classify_region(img_bgr, region_mask)
        weight = _SEVERITY_WEIGHTS[severity]

        if region_type == "corrosion":
            corrosion_count += 1
            corrosion_pixel_sum += area
        else:
            stain_count += 1
            stain_pixel_sum += area

        weighted_pixel_sum += area * weight
        severity_dist[severity] += 1

        if severity_order[severity] > severity_order[max_severity]:
            max_severity = severity

    corrosion_area_ratio = float(corrosion_pixel_sum / total_pixels) if total_pixels > 0 else 0.0
    stain_area_ratio = float(stain_pixel_sum / total_pixels) if total_pixels > 0 else 0.0
    weighted_area_ratio = float(weighted_pixel_sum / total_pixels) if total_pixels > 0 else 0.0

    # --- 安全评分 (0-100) ---
    # 基于锈蚀(非锈斑)的加权面积，越小越安全
    # weighted_area_ratio 上限假设 0.15 为满分差
    safety_raw = 1.0 - min(weighted_area_ratio / 0.15, 1.0)
    # 重度锈蚀额外扣分
    severe_penalty = severity_dist["severe"] * 0.05
    safety_score = max(0, min(100, int(safety_raw * 100 - severe_penalty * 100)))

    # --- 美观评分 (0-100) ---
    # 基于全部检测面积（包括锈斑）
    total_area_ratio = corrosion_area_ratio + stain_area_ratio
    aesthetic_raw = 1.0 - min(total_area_ratio / 0.10, 1.0)
    aesthetic_score = max(0, min(100, int(aesthetic_raw * 100)))

    # --- 维修成本估算 ---
    cost_min = 0
    cost_max = 0
    days_min = 0
    days_max = 0
    for sev_key, sev_count in severity_dist.items():
        if sev_count > 0:
            cost_min += _REPAIR_COST_TABLE[sev_key]["min"] * sev_count
            cost_max += _REPAIR_COST_TABLE[sev_key]["max"] * sev_count
            days_min = max(days_min, _REPAIR_DAYS_TABLE[sev_key]["min"])
            days_max = max(days_max, _REPAIR_DAYS_TABLE[sev_key]["max"])

    return {
        "corrosion_count": corrosion_count,
        "stain_count": stain_count,
        "corrosion_area_ratio": round(corrosion_area_ratio, 6),
        "stain_area_ratio": round(stain_area_ratio, 6),
        "weighted_area_ratio": round(weighted_area_ratio, 6),
        "safety_score": safety_score,
        "aesthetic_score": aesthetic_score,
        "severity_distribution": severity_dist,
        "estimated_repair_cost_per_m2": {
            "min": cost_min,
            "max": cost_max,
            "unit": "CNY",
        },
        "estimated_repair_days": {"min": days_min, "max": days_max},
    }


def _analyze_yolo_regions(img_bgr, result):
    """
    对 YOLO 检测/分割结果进行二次分析。
    如果有 mask 数据，使用 mask；否则使用 bbox 近似。
    """
    h, w = img_bgr.shape[:2]
    total_pixels = h * w
    boxes = result.boxes

    if boxes is None or boxes.xyxy is None or len(boxes.xyxy) == 0:
        return {
            "corrosion_count": 0,
            "stain_count": 0,
            "corrosion_area_ratio": 0.0,
            "stain_area_ratio": 0.0,
            "weighted_area_ratio": 0.0,
            "safety_score": 100,
            "aesthetic_score": 100,
            "severity_distribution": {"light": 0, "moderate": 0, "severe": 0},
            "estimated_repair_cost_per_m2": {"min": 0, "max": 0, "unit": "CNY"},
            "estimated_repair_days": {"min": 0, "max": 0},
        }

    xyxy = boxes.xyxy.cpu().numpy()
    masks_obj = getattr(result, "masks", None)
    has_masks = (
        masks_obj is not None
        and hasattr(masks_obj, "data")
        and masks_obj.data.ndim == 3
        and masks_obj.data.shape[0] > 0
    )

    corrosion_count = 0
    stain_count = 0
    corrosion_pixel_sum = 0
    stain_pixel_sum = 0
    weighted_pixel_sum = 0.0
    severity_dist = {"light": 0, "moderate": 0, "severe": 0}

    for i in range(len(xyxy)):
        if has_masks:
            single_mask = masks_obj.data[i].cpu().numpy()
            region_mask = (single_mask > 0.5).astype(np.uint8) * 255
            if region_mask.shape != (h, w):
                region_mask = cv2.resize(region_mask, (w, h), interpolation=cv2.INTER_NEAREST)
        else:
            x1, y1, x2, y2 = xyxy[i]
            x1, y1 = max(0, int(x1)), max(0, int(y1))
            x2, y2 = min(w, int(x2)), min(h, int(y2))
            region_mask = np.zeros((h, w), dtype=np.uint8)
            region_mask[y1:y2, x1:x2] = 255

        area = float(np.sum(region_mask > 0))
        if area < 50:
            continue

        region_type, severity = _classify_region(img_bgr, region_mask)
        weight = _SEVERITY_WEIGHTS[severity]

        if region_type == "corrosion":
            corrosion_count += 1
            corrosion_pixel_sum += area
        else:
            stain_count += 1
            stain_pixel_sum += area

        weighted_pixel_sum += area * weight
        severity_dist[severity] += 1

    corrosion_area_ratio = corrosion_pixel_sum / total_pixels if total_pixels > 0 else 0.0
    stain_area_ratio = stain_pixel_sum / total_pixels if total_pixels > 0 else 0.0
    weighted_area_ratio = weighted_pixel_sum / total_pixels if total_pixels > 0 else 0.0

    safety_raw = 1.0 - min(weighted_area_ratio / 0.15, 1.0)
    severe_penalty = severity_dist["severe"] * 0.05
    safety_score = max(0, min(100, int(safety_raw * 100 - severe_penalty * 100)))

    total_area_ratio = corrosion_area_ratio + stain_area_ratio
    aesthetic_raw = 1.0 - min(total_area_ratio / 0.10, 1.0)
    aesthetic_score = max(0, min(100, int(aesthetic_raw * 100)))

    cost_min = 0
    cost_max = 0
    days_min = 0
    days_max = 0
    for sev_key, sev_count in severity_dist.items():
        if sev_count > 0:
            cost_min += _REPAIR_COST_TABLE[sev_key]["min"] * sev_count
            cost_max += _REPAIR_COST_TABLE[sev_key]["max"] * sev_count
            days_min = max(days_min, _REPAIR_DAYS_TABLE[sev_key]["min"])
            days_max = max(days_max, _REPAIR_DAYS_TABLE[sev_key]["max"])

    return {
        "corrosion_count": corrosion_count,
        "stain_count": stain_count,
        "corrosion_area_ratio": round(corrosion_area_ratio, 6),
        "stain_area_ratio": round(stain_area_ratio, 6),
        "weighted_area_ratio": round(weighted_area_ratio, 6),
        "safety_score": safety_score,
        "aesthetic_score": aesthetic_score,
        "severity_distribution": severity_dist,
        "estimated_repair_cost_per_m2": {
            "min": cost_min,
            "max": cost_max,
            "unit": "CNY",
        },
        "estimated_repair_days": {"min": days_min, "max": days_max},
    }


def _get_model(model_path, model_type):
    if model_type == "deeplab":
        if DeepLab is None:
            raise ImportError("DeepLab module missing")
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model = DeepLab(num_classes=2, backbone="mobilenet", pretrained=False)
        checkpoint = torch.load(model_path, map_location=device)
        state_dict = checkpoint["model"] if "model" in checkpoint else checkpoint
        new_state_dict = {k.replace("_orig_mod.", ""): v for k, v in state_dict.items()}
        model.load_state_dict(new_state_dict, strict=False)
        model.to(device)
        model.eval()
        return model
    else:
        # YOLO
        if YOLO is None:
            raise ImportError("Ultralytics YOLO module missing")
        return YOLO(model_path)


def _compute_yolo_stats(result, shape):
    h, w = shape
    boxes = result.boxes
    count = 0
    area_ratio = 0.0
    avg_conf = 0.0

    if boxes is not None and boxes.xyxy is not None:
        xyxy = boxes.xyxy.cpu().numpy()
        count = len(xyxy)
        if count > 0:
            masks_obj = getattr(result, "masks", None)
            if masks_obj is not None and hasattr(masks_obj, "data"):
                masks_data = masks_obj.data.cpu().numpy()
                if masks_data.ndim == 3 and masks_data.shape[0] > 0:
                    mask_union = np.any(masks_data > 0.5, axis=0).astype(np.uint8)
                    if mask_union.shape != (h, w):
                        mask_union = cv2.resize(
                            mask_union, (w, h), interpolation=cv2.INTER_NEAREST
                        )
                    area_ratio = np.sum(mask_union) / (h * w)
            else:
                mask = np.zeros((h, w), dtype=np.uint8)
                for x1, y1, x2, y2 in xyxy:
                    x1, y1 = max(0, int(x1)), max(0, int(y1))
                    x2, y2 = min(w, int(x2)), min(h, int(y2))
                    mask[y1:y2, x1:x2] = 1
                area_ratio = np.sum(mask) / (h * w)

            confs = boxes.conf.cpu().numpy() if boxes.conf is not None else np.array([])
            avg_conf = float(confs.mean()) if confs.size > 0 else 0.0

    return count, area_ratio, avg_conf


def run_inference(image_path, model_path, output_path, conf, iou, imgsz, max_det):
    # 1. 读取图片
    img_bgr = cv2.imread(image_path)
    if img_bgr is None:
        raise ValueError(f"Could not read image: {image_path}")
    h, w = img_bgr.shape[:2]

    # 2. 判断模型类型
    model_type = "deeplab" if model_path.endswith(".pth") else "yolo"
    model = _get_model(model_path, model_type)

    stats = {"count": 0, "area_ratio": 0.0, "avg_conf": 0.0}
    annotated_bgr = None

    # 3. 推理逻辑
    if model_type == "deeplab":
        device = next(model.parameters()).device
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        img_resized = cv2.resize(img_rgb, (256, 256))

        transform = transforms.Compose(
            [
                transforms.ToTensor(),
                transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
            ]
        )
        input_tensor = transform(img_resized).unsqueeze(0).to(device)

        with torch.no_grad():
            output = model(input_tensor)
            probs = F.softmax(output, dim=1)
            rust_prob_map = probs[0, 1, :, :].cpu().numpy()

        prob_map_full = cv2.resize(
            rust_prob_map, (w, h), interpolation=cv2.INTER_LINEAR
        )
        prob_uint8 = (prob_map_full * 255).astype(np.uint8)

        mean_prob = np.mean(prob_map_full)
        if mean_prob > 0.4:
            _, mask_binary = cv2.threshold(
                prob_uint8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
            )
        else:
            _, mask_binary = cv2.threshold(
                prob_uint8, int(conf * 255), 255, cv2.THRESH_BINARY
            )

        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        mask_clean = cv2.morphologyEx(mask_binary, cv2.MORPH_OPEN, kernel, iterations=1)

        annotated_bgr = img_bgr.copy()
        contours, _ = cv2.findContours(
            mask_clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        rust_blob_count = 0
        rust_pixel_sum = 0
        conf_sum = 0.0

        for cnt in contours:
            if cv2.contourArea(cnt) < 50:
                continue
            rust_blob_count += 1
            rust_pixel_sum += cv2.contourArea(cnt)

            bx, by, bw, bh = cv2.boundingRect(cnt)
            roi_prob = prob_map_full[by : by + bh, bx : bx + bw]
            roi_mask = mask_clean[by : by + bh, bx : bx + bw]
            if np.sum(roi_mask) > 0:
                blob_conf = float(np.mean(roi_prob[roi_mask > 0]))
            else:
                blob_conf = 0.0
            conf_sum += blob_conf

            cv2.drawContours(annotated_bgr, [cnt], -1, (0, 255, 0), 2)

        if rust_blob_count > 0:
            color_mask = np.zeros_like(img_bgr)
            color_mask[mask_clean > 0] = [0, 0, 255]
            annotated_bgr = cv2.addWeighted(annotated_bgr, 1.0, color_mask, 0.35, 0)

        stats["count"] = rust_blob_count
        stats["area_ratio"] = float(rust_pixel_sum / (h * w))
        stats["avg_conf"] = (
            float(conf_sum / rust_blob_count) if rust_blob_count > 0 else 0.0
        )

        # 二次分析：锈蚀/锈斑分类、深度权重、安全评分
        stats["rust_analysis"] = _analyze_rust_regions(img_bgr, contours, mask_clean)

    else:
        # YOLO
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        results = model.predict(
            source=img_rgb,
            conf=conf,
            iou=iou,
            imgsz=imgsz,
            max_det=max_det,
            verbose=False,
        )
        res = results[0]

        # Check if classification result
        if hasattr(res, "probs") and res.probs is not None:
            # === Classification Logic ===
            # 1. Extract Classification Info
            class_names = model.names
            top1_index = int(res.probs.top1)
            top1_name = class_names[top1_index]
            top1_conf = float(res.probs.top1conf.item())

            # 2. Run Segmentation (rust_seg_v2) for visual result
            seg_model_path = os.path.join(os.getcwd(), "runs", "rust_seg_v2", "weights", "best.pt")
            if not os.path.exists(seg_model_path):
                # Fallback: try relative to script if cwd is wrong
                script_dir = os.path.dirname(os.path.abspath(__file__))
                seg_model_path = os.path.join(script_dir, "..", "runs", "rust_seg_v2", "weights", "best.pt")
            
            if not os.path.exists(seg_model_path):
                print(f"Warning: Segmentation model not found at {seg_model_path}, using classification plot", file=sys.stderr)
                # res.plot() returns RGB because input was RGB
                annotated_rgb = res.plot()
                annotated_bgr = cv2.cvtColor(annotated_rgb, cv2.COLOR_RGB2BGR)
                # Dummy stats
                stats["count"] = 0
                stats["area_ratio"] = 0.0
                stats["avg_conf"] = top1_conf
            else:
                seg_model = YOLO(seg_model_path)
                seg_results = seg_model.predict(
                    source=img_rgb,
                    conf=conf,
                    iou=iou,
                    imgsz=imgsz,
                    max_det=max_det,
                    verbose=False
                )
                seg_res = seg_results[0]
                
                # seg_res.plot() returns RGB because input was RGB
                annotated_rgb = seg_res.plot()
                annotated_bgr = cv2.cvtColor(annotated_rgb, cv2.COLOR_RGB2BGR)
                
                count, area, avg = _compute_yolo_stats(seg_res, (h, w))
                stats["count"] = count
                stats["area_ratio"] = area
                stats["avg_conf"] = avg

                # 二次分析：锈蚀/锈斑分类
                stats["rust_analysis"] = _analyze_yolo_regions(img_bgr, seg_res)

            # Add classification info to stats
            stats["classification"] = {
                "label": top1_name,
                "confidence": top1_conf
            }

        else:
            # === Detection/Segmentation Logic ===
            # res.plot() returns the image in the same channel format as input source (RGB in our case)
            annotated_rgb = res.plot()
            # Convert RGB back to BGR for cv2.imwrite
            annotated_bgr = cv2.cvtColor(annotated_rgb, cv2.COLOR_RGB2BGR)

            count, area, avg = _compute_yolo_stats(res, (h, w))
            stats["count"] = count
            stats["area_ratio"] = area
            stats["avg_conf"] = avg

            # 二次分析：锈蚀/锈斑分类
            stats["rust_analysis"] = _analyze_yolo_regions(img_bgr, res)

    # 4. 保存结果图
    cv2.imwrite(output_path, annotated_bgr)

    # 5. 输出 JSON 结果
    result = {"success": True, "metrics": stats, "output_path": output_path}
    print(json.dumps(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--iou", type=float, default=0.45)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--max_det", type=int, default=300)

    args = parser.parse_args()

    try:
        run_inference(
            args.image,
            args.model,
            args.output,
            args.conf,
            args.iou,
            args.imgsz,
            args.max_det,
        )
    except Exception as e:
        err = {"success": False, "error": str(e)}
        print(json.dumps(err))
        sys.exit(1)
