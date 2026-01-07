import os
import io
import base64
import time
import uuid
import csv
from typing import Dict, Tuple, Any
import threading
import queue
import glob

from flask import Flask, request, jsonify, render_template
import numpy as np
import cv2

# ==================== 依赖导入 (YOLO & Torch) ====================
# 1. 导入 PyTorch 相关 (用于 DeepLab)
try:
    import torch
    import torch.nn.functional as F
    from torchvision import transforms
except ImportError:
    torch = None

# 2. 导入 DeepLab 定义
try:
    from deeplabv3plus import DeepLab
except ImportError:
    DeepLab = None

# 3. 导入 YOLO
try:
    from ultralytics import YOLO  # 如果存在则直接使用
except Exception:
    YOLO = None

# ==================== Flask 配置 ====================
app = Flask(
    __name__, template_folder=os.path.join(os.path.dirname(__file__), "templates")
)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 单请求最大50MB

# ==================== 全局变量 ====================
# 缓存加载的模型: key -> (model_instance, model_type_string)
_loaded_models: Dict[str, Tuple[object, str]] = {}

_jobs_lock = threading.Lock()
_jobs: Dict[str, Dict] = {}
_job_queue: "queue.Queue" = queue.Queue(maxsize=100)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 默认提供的基础模型文件
MODEL_FILES = {
    "yolo11s.pt": os.path.join(BASE_DIR, "yolo11s.pt"),
    "yolo11n.pt": os.path.join(BASE_DIR, "yolo11n.pt"),
}

# Web 数据目录
WEB_DATA_DIR = os.path.join(BASE_DIR, "web_data")
UPLOAD_DIR = os.path.join(WEB_DATA_DIR, "uploads")
OUTPUT_DIR = os.path.join(WEB_DATA_DIR, "outputs")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)


# ==================== 核心逻辑函数 ====================


def discover_models() -> Dict[str, str]:
    """发现 runs 目录中的 best.pt (YOLO) 和 best.pth (DeepLab)"""
    discovered: Dict[str, str] = {}
    runs_dir = os.path.join(BASE_DIR, "runs")

    if os.path.isdir(runs_dir):
        for root, dirs, files in os.walk(runs_dir):
            # 1. 寻找 YOLO 权重
            if os.path.basename(root) == "weights" and "best.pt" in files:
                rel = os.path.relpath(os.path.join(root, "best.pt"), BASE_DIR)
                key = rel.replace("\\", "/")
                discovered[key] = os.path.join(BASE_DIR, rel)

            # 2. 寻找 DeepLab 权重 (假设直接在 runs/exp/ 或者是 weights 下)
            if "best.pth" in files:
                rel = os.path.relpath(os.path.join(root, "best.pth"), BASE_DIR)
                key = rel.replace("\\", "/")
                discovered[key] = os.path.join(BASE_DIR, rel)

    return discovered


# 初始化时合并发现的模型
MODEL_FILES.update(discover_models())


def _get_model(model_key: str) -> Tuple[object, str]:
    """
    获取或加载模型。
    Returns: (model_instance, model_type)
    model_type 可能是 'yolo' 或 'deeplab'
    """
    # 路径解析
    candidate_path = model_key
    if not os.path.isabs(candidate_path):
        candidate_path = os.path.join(BASE_DIR, candidate_path)

    if os.path.exists(candidate_path):
        model_path = candidate_path
    else:
        model_path = MODEL_FILES.get(model_key, None)

    if model_path is None or not os.path.exists(model_path):
        raise FileNotFoundError(f"模型文件不存在: {model_key}")

    # 检查缓存
    if model_path in _loaded_models:
        return _loaded_models[model_path]

    # 判断模型类型并加载
    if model_path.endswith(".pth"):
        # === Load DeepLab ===
        if DeepLab is None or torch is None:
            raise ImportError("缺少 DeepLab 或 PyTorch 依赖，无法加载 .pth 模型")

        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        # 这里假设是二分类 (background, rust)
        model = DeepLab(num_classes=2, backbone="mobilenet", pretrained=False)
        checkpoint = torch.load(model_path, map_location=device)
        state_dict = checkpoint["model"] if "model" in checkpoint else checkpoint
        # 去除 DDP 训练可能产生的 '_orig_mod.' 前缀
        new_state_dict = {k.replace("_orig_mod.", ""): v for k, v in state_dict.items()}
        model.load_state_dict(new_state_dict, strict=False)
        model.to(device)
        model.eval()

        _loaded_models[model_path] = (model, "deeplab")
        return model, "deeplab"
    else:
        # === Load YOLO ===
        if YOLO is None:
            from ultralytics import YOLO as _YOLO

            model_cls = _YOLO
        else:
            model_cls = YOLO

        model = model_cls(model_path)
        _loaded_models[model_path] = (model, "yolo")
        return model, "yolo"


def _encode_image_to_base64(img_bgr: np.ndarray) -> str:
    success, buffer = cv2.imencode(".png", img_bgr)
    if not success:
        raise RuntimeError("图像编码为PNG失败")
    return base64.b64encode(buffer.tobytes()).decode("utf-8")


def _model_dir_name(model_key: str) -> str:
    """根据模型key生成输出文件夹名"""
    key_norm = model_key.replace("\\", "/").strip()
    rel = key_norm
    try:
        if os.path.isabs(model_key):
            rel = os.path.relpath(model_key, BASE_DIR).replace("\\", "/")
    except Exception:
        pass
    parts = rel.split("/")
    if "runs" in parts:
        try:
            # 尝试提取 runs 后的目录名作为实验名
            idx = parts.index("runs")
            run_name = parts[idx + 1] if idx + 1 < len(parts) else None
            if run_name and run_name != "weights":
                return run_name
        except ValueError:
            pass
    stem = os.path.splitext(os.path.basename(rel))[0]
    safe = "".join(ch if ch.isalnum() or ch in ("-", "_", ".") else "_" for ch in stem)
    return safe or "model_outputs"


# YOLO 专用统计函数
def _compute_yolo_stats(result, img_shape: Tuple[int, int]) -> Dict:
    h, w = img_shape
    boxes = result.boxes
    count = 0
    area_ratio = 0.0
    avg_conf = 0.0

    if boxes is not None and boxes.xyxy is not None:
        xyxy = boxes.xyxy.cpu().numpy()
        count = xyxy.shape[0]
        if count > 0:
            masks_obj = getattr(result, "masks", None)
            # 优先计算掩膜面积，如果没有掩膜则计算框的并集面积
            if masks_obj is not None:
                # 简化的掩膜面积计算
                if hasattr(masks_obj, "data"):
                    masks_data = masks_obj.data.cpu().numpy()
                    if masks_data.ndim == 3 and masks_data.shape[0] > 0:
                        # Resize mask to original image if needed
                        mask_union = np.any(masks_data > 0.5, axis=0).astype(np.uint8)
                        if mask_union.shape != (h, w):
                            mask_union = cv2.resize(
                                mask_union, (w, h), interpolation=cv2.INTER_NEAREST
                            )
                        area_ratio = np.sum(mask_union) / (h * w)
            else:
                # 框并集面积
                mask = np.zeros((h, w), dtype=np.uint8)
                for x1, y1, x2, y2 in xyxy:
                    x1, y1 = max(0, int(x1)), max(0, int(y1))
                    x2, y2 = min(w, int(x2)), min(h, int(y2))
                    mask[y1:y2, x1:x2] = 1
                area_ratio = np.sum(mask) / (h * w)

            confs = boxes.conf.cpu().numpy() if boxes.conf is not None else np.array([])
            avg_conf = float(confs.mean()) if confs.size > 0 else 0.0

    return {
        "count": int(count),
        "area_ratio": float(area_ratio),
        "avg_conf": float(avg_conf),
    }


def _process_image_bytes(
    file_bytes: bytes,
    filename: str,
    model_key: str,
    conf: float,
    iou: float,
    imgsz: int,
    max_det: int,
):
    # 1. 解码图像
    safe_name = os.path.basename(filename or "未命名图像")
    nparr = np.frombuffer(file_bytes, np.uint8)
    img_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img_bgr is None:
        raise RuntimeError("图像解码失败")
    h, w = img_bgr.shape[:2]

    # 2. 获取模型
    model, model_type = _get_model(model_key)

    # 初始化输出变量
    annotated_bgr = None
    stats = {"count": 0, "area_ratio": 0.0, "avg_conf": 0.0}

    # 3. 分支处理
    if model_type == "deeplab":
        # ================= DeepLab 处理逻辑 (来自 Code B) =================
        device = next(model.parameters()).device
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        # 固定 DeepLab 常用输入尺寸，也可通过参数调整
        input_size = (256, 256)
        img_resized = cv2.resize(img_rgb, input_size)

        # 预处理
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
            # 假设 index 1 是目标类(锈迹)
            rust_prob_map = probs[0, 1, :, :].cpu().numpy()

        # 还原到原图尺寸
        prob_map_full = cv2.resize(
            rust_prob_map, (w, h), interpolation=cv2.INTER_LINEAR
        )

        # 阈值处理
        mean_prob = np.mean(prob_map_full)
        prob_uint8 = (prob_map_full * 255).astype(np.uint8)

        # 动态/静态阈值选择
        if mean_prob > 0.4:
            # 如果背景干扰大，尝试 OTSU
            _, mask_binary = cv2.threshold(
                prob_uint8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
            )
        else:
            # 否则使用用户传入的 conf 作为阈值
            thresh_val = int(conf * 255)
            _, mask_binary = cv2.threshold(
                prob_uint8, thresh_val, 255, cv2.THRESH_BINARY
            )

        # 形态学去噪
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        mask_clean = cv2.morphologyEx(mask_binary, cv2.MORPH_OPEN, kernel, iterations=1)

        # 绘制逻辑
        annotated_bgr = img_bgr.copy()
        contours, _ = cv2.findContours(
            mask_clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        valid_mask = np.zeros_like(mask_clean)
        rust_blob_count = 0
        rust_pixel_sum = 0
        conf_sum = 0.0

        contour_color = (0, 255, 0)  # 亮绿色轮廓

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < 50:  # 过滤太小的噪点
                continue

            rust_blob_count += 1
            rust_pixel_sum += area
            cv2.drawContours(valid_mask, [cnt], -1, 1, -1)

            # 计算该区域的平均置信度
            bx, by, bw, bh = cv2.boundingRect(cnt)
            # 确保切片不越界
            roi_prob = prob_map_full[by : by + bh, bx : bx + bw]
            roi_mask = mask_clean[by : by + bh, bx : bx + bw]
            if np.sum(roi_mask) > 0:
                blob_conf = float(np.mean(roi_prob[roi_mask > 0]))
            else:
                blob_conf = 0.0
            conf_sum += blob_conf

            # 1. 画轮廓线
            cv2.drawContours(annotated_bgr, [cnt], -1, contour_color, 2)

            # 2. 画标签
            topmost = tuple(cnt[cnt[:, :, 1].argmin()][0])
            label_txt = f"{blob_conf:.2f}"
            (t_w, t_h), _ = cv2.getTextSize(label_txt, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)

            label_pos_y = max(0, topmost[1] - 5)
            # 标签背景
            cv2.rectangle(
                annotated_bgr,
                (topmost[0], label_pos_y - t_h - 2),
                (topmost[0] + t_w, label_pos_y + 2),
                contour_color,
                -1,
            )
            # 标签文字
            cv2.putText(
                annotated_bgr,
                label_txt,
                (topmost[0], label_pos_y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 0, 0),
                1,
                cv2.LINE_AA,
            )

        # 红色半透明填充
        if rust_blob_count > 0:
            color_mask = np.zeros_like(img_bgr)
            color_mask[valid_mask == 1] = [0, 0, 255]  # BGR Red
            annotated_bgr = cv2.addWeighted(annotated_bgr, 1.0, color_mask, 0.35, 0)

        # 统计结果
        stats["count"] = rust_blob_count
        stats["area_ratio"] = float(rust_pixel_sum / (h * w))
        stats["avg_conf"] = (
            float(conf_sum / rust_blob_count) if rust_blob_count > 0 else 0.0
        )

    else:
        # ================= YOLO 处理逻辑 (来自 Code A) =================
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        results = model.predict(
            source=img_rgb,
            conf=conf,
            iou=iou,
            imgsz=imgsz,
            max_det=max_det,
            verbose=False,
        )
        if not results:
            raise RuntimeError("模型未返回检测结果")
        res = results[0]

        # 绘图
        annotated_rgb = res.plot()
        annotated_bgr = cv2.cvtColor(annotated_rgb, cv2.COLOR_RGB2BGR)

        # 统计
        stats = _compute_yolo_stats(res, (h, w))

    # 4. 后处理保存 (通用)
    img_base64 = _encode_image_to_base64(annotated_bgr)

    # 保存原始图
    ts = time.strftime("%Y%m%d-%H%M%S")
    uid = uuid.uuid4().hex[:8]
    name_no_ext, ext = os.path.splitext(safe_name)
    saved_original = os.path.join(UPLOAD_DIR, f"{ts}_{uid}_{safe_name}")
    with open(saved_original, "wb") as f_out:
        f_out.write(file_bytes)

    # 保存结果图
    model_subdir = _model_dir_name(model_key)
    per_model_output_dir = os.path.join(OUTPUT_DIR, model_subdir)
    os.makedirs(per_model_output_dir, exist_ok=True)
    saved_output = os.path.join(
        per_model_output_dir, f"{ts}_{uid}_{name_no_ext}_detected.png"
    )
    cv2.imwrite(saved_output, annotated_bgr)

    rel_original = os.path.relpath(saved_original, BASE_DIR)
    rel_output = os.path.relpath(saved_output, BASE_DIR)

    # 写入 CSV
    csv_path = os.path.join(WEB_DATA_DIR, "results.csv")
    write_header = not os.path.exists(csv_path)
    try:
        with open(csv_path, "a", newline="", encoding="utf-8") as csvfile:
            writer = csv.writer(csvfile)
            if write_header:
                writer.writerow(
                    [
                        "timestamp",
                        "original_filename",
                        "saved_output_path",
                        "count",
                        "area_ratio",
                        "avg_conf",
                        "model",
                        "conf",
                        "type",
                    ]
                )
            writer.writerow(
                [
                    ts,
                    safe_name,
                    rel_output,
                    stats["count"],
                    f"{stats['area_ratio']:.4f}",
                    f"{stats['avg_conf']:.2f}",
                    model_key,
                    conf,
                    model_type,
                ]
            )
    except Exception:
        pass

    return {
        "success": True,
        "filename": filename,
        "image_base64": img_base64,
        "metrics": {
            "检测数量": stats["count"],
            "面积比例": float(stats["area_ratio"]),
            "平均置信度": float(stats["avg_conf"]),
        },
        "params": {
            "model": model_key,
            "conf": conf,
            "iou": iou,
            "imgsz": imgsz,
            "type": model_type,
        },
        "saved": {
            "original_path": rel_original,
            "output_path": rel_output,
        },
    }


def _queue_worker():
    while True:
        job = _job_queue.get()
        if job is None:
            _job_queue.task_done()
            break
        job_id = job["job_id"]
        with _jobs_lock:
            _jobs[job_id] = {"status": "running"}
        try:
            result = _process_image_bytes(
                job["file_bytes"],
                job["filename"],
                job["model"],
                job["conf"],
                job["iou"],
                job["imgsz"],
                job["max_det"],
            )
            with _jobs_lock:
                _jobs[job_id] = {"status": "done", "result": result}
        except Exception as e:
            with _jobs_lock:
                _jobs[job_id] = {"status": "error", "message": str(e)}
        finally:
            _job_queue.task_done()


# 启动后台线程
_worker_thread = threading.Thread(target=_queue_worker, daemon=True)
_worker_thread.start()


# ==================== 路由定义 ====================


@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


@app.route("/models", methods=["GET"])
def list_models():
    MODEL_FILES.update(discover_models())
    items = []
    for key, path in MODEL_FILES.items():
        display = key
        # 增加显示逻辑区分 YOLO 和 DeepLab
        if key.endswith(".pth"):
            display = f"{key} (DeepLab分割)"
        elif key.endswith("best.pt"):
            display = f"{key} (YOLO最佳权重)"
        elif "yolo11" in key:
            display = f"{key} (YOLO基础模型)"

        items.append({"key": key, "path": path, "name": display})
    return jsonify({"success": True, "models": items})


@app.route("/detect", methods=["POST"])
def detect():
    try:
        if "file" not in request.files:
            return jsonify({"success": False, "message": "未收到文件"}), 400
        file = request.files["file"]
        filename = file.filename or "未命名图像"
        file_bytes = file.read()

        model_key = request.form.get("model", "yolo11s.pt")
        conf = float(request.form.get("conf", 0.25))
        iou = float(request.form.get("iou", 0.45))
        imgsz = int(request.form.get("imgsz", 640))
        max_det = int(request.form.get("max_det", 300))

        result = _process_image_bytes(
            file_bytes, filename, model_key, conf, iou, imgsz, max_det
        )
        return jsonify(result)
    except Exception as e:
        import traceback

        traceback.print_exc()
        return jsonify({"success": False, "message": f"检测失败: {str(e)}"}), 500


@app.route("/enqueue", methods=["POST"])
def enqueue():
    try:
        if "file" not in request.files:
            return jsonify({"success": False, "message": "未收到文件"}), 400
        file = request.files["file"]
        file_bytes = file.read()

        # 参数获取
        model_key = request.form.get("model", "yolo11s.pt")
        conf = float(request.form.get("conf", 0.25))
        iou = float(request.form.get("iou", 0.45))
        imgsz = int(request.form.get("imgsz", 640))
        max_det = int(request.form.get("max_det", 300))

        job_id = uuid.uuid4().hex
        with _jobs_lock:
            _jobs[job_id] = {"status": "queued"}
        _job_queue.put(
            {
                "job_id": job_id,
                "file_bytes": file_bytes,
                "filename": file.filename,
                "model": model_key,
                "conf": conf,
                "iou": iou,
                "imgsz": imgsz,
                "max_det": max_det,
            }
        )
        return jsonify({"success": True, "job_id": job_id})
    except Exception as e:
        return jsonify({"success": False, "message": f"入队失败: {str(e)}"}), 500


@app.route("/jobs/<job_id>", methods=["GET"])
def job_status(job_id: str):
    with _jobs_lock:
        info = _jobs.get(job_id)
    if not info:
        return jsonify({"success": False, "status": "not_found"}), 404

    resp = {"success": True, "status": info.get("status")}
    if info.get("status") == "done":
        resp["result"] = info.get("result")
    elif info.get("status") == "error":
        resp["message"] = info.get("message", "未知错误")
        resp["success"] = False

    return jsonify(resp)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000, debug=False)
