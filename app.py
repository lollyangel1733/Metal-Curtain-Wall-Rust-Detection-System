import os
import time
import uuid
import csv
import base64
import glob
import numpy as np
import cv2
import torch
import torch.nn.functional as F
from flask import Flask, request, jsonify, render_template
from torchvision import transforms

try:
    from ultralytics import YOLO
except ImportError:
    YOLO = None
try:
    from deeplabv3plus import DeepLab
except ImportError:
    DeepLab = None

app = Flask(
    __name__, template_folder=os.path.join(os.path.dirname(__file__), "templates")
)

# 配置
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DATA_DIR = os.path.join(BASE_DIR, "web_data")
UPLOAD_DIR = os.path.join(WEB_DATA_DIR, "uploads")
OUTPUT_DIR = os.path.join(WEB_DATA_DIR, "outputs")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

_loaded_models = {}


def discover_models():
    models = []
    root_yolos = glob.glob(os.path.join(BASE_DIR, "yolo*.pt"))
    for p in root_yolos:
        models.append(
            {
                "key": os.path.basename(p),
                "path": p,
                "name": f"{os.path.basename(p)} (官方)",
            }
        )
    runs_dir = os.path.join(BASE_DIR, "runs")
    if os.path.exists(runs_dir):
        for root, dirs, files in os.walk(runs_dir):
            for f in files:
                if f in ["best.pt", "best.pth"]:
                    full_path = os.path.join(root, f)
                    try:
                        path_parts = full_path.replace("\\", "/").split("/")
                        if "weights" in path_parts:
                            idx = path_parts.index("weights")
                            exp_name = path_parts[idx - 1]
                        else:
                            exp_name = "custom"
                    except:
                        exp_name = "unknown"
                    rel_path = os.path.relpath(full_path, BASE_DIR).replace("\\", "/")
                    tag = "YOLO" if f.endswith(".pt") else "DeepLab"
                    models.append(
                        {
                            "key": rel_path,
                            "path": full_path,
                            "name": f"{exp_name} ({tag})",
                        }
                    )
    return models


def get_model_instance(model_key):
    available = discover_models()
    target_path = next(
        (
            m["path"]
            for m in available
            if m["key"] == model_key or m["path"] == model_key
        ),
        model_key,
    )
    if not target_path and os.path.exists(model_key):
        target_path = model_key
    if not target_path and os.path.exists(os.path.join(BASE_DIR, model_key)):
        target_path = os.path.join(BASE_DIR, model_key)
    if not target_path:
        raise FileNotFoundError(f"Model not found: {model_key}")

    if target_path in _loaded_models:
        return _loaded_models[target_path]

    is_deeplab = target_path.endswith(".pth") or "deeplab" in target_path.lower()
    if is_deeplab:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model = DeepLab(num_classes=2, backbone="mobilenet", pretrained=False)
        checkpoint = torch.load(target_path, map_location=device)
        state_dict = checkpoint["model"] if "model" in checkpoint else checkpoint
        new_state_dict = {k.replace("_orig_mod.", ""): v for k, v in state_dict.items()}
        model.load_state_dict(new_state_dict, strict=False)
        model.to(device).eval()
        _loaded_models[target_path] = (model, "deeplab")
        return model, "deeplab"
    else:
        model = YOLO(target_path)
        _loaded_models[target_path] = (model, "yolo")
        return model, "yolo"


def _encode_base64(img_bgr):
    _, buf = cv2.imencode(".png", img_bgr)
    return base64.b64encode(buf).decode("utf-8")


@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


@app.route("/models", methods=["GET"])
def list_models_route():
    return jsonify({"success": True, "models": discover_models()})


@app.route("/detect", methods=["POST"])
def detect():
    try:
        if "file" not in request.files:
            return jsonify({"success": False, "message": "No file"}), 400
        file = request.files["file"]
        model_key = request.form.get("model", "")
        conf_thresh = float(request.form.get("conf", 0.25))

        file_bytes = file.read()
        np_arr = np.frombuffer(file_bytes, np.uint8)
        img_bgr = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        h, w = img_bgr.shape[:2]

        model, m_type = get_model_instance(model_key)
        annotated_bgr = img_bgr.copy()

        final_count = 0
        final_area_ratio = 0.0
        final_avg_conf = 0.0

        # ================= DeepLab: 完美贴合轮廓版 =================
        if m_type == "deeplab":
            device = next(model.parameters()).device
            img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
            img_resized = cv2.resize(img_rgb, (256, 256))
            input_tensor = (
                transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])(
                    transforms.ToTensor()(img_resized)
                )
                .unsqueeze(0)
                .to(device)
            )

            with torch.no_grad():
                probs = F.softmax(model(input_tensor), dim=1)
                rust_prob_map = probs[0, 1, :, :].cpu().numpy()

            prob_map_full = cv2.resize(
                rust_prob_map, (w, h), interpolation=cv2.INTER_LINEAR
            )

            # 智能阈值 (防止全红)
            mean_prob = np.mean(prob_map_full)
            prob_uint8 = (prob_map_full * 255).astype(np.uint8)
            if mean_prob > 0.4:
                otsu_val, mask_binary = cv2.threshold(
                    prob_uint8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
                )
            else:
                _, mask_binary = cv2.threshold(
                    prob_uint8, int(conf_thresh * 255), 255, cv2.THRESH_BINARY
                )

            # 简单的开运算去除噪点
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
            mask_clean = cv2.morphologyEx(
                mask_binary, cv2.MORPH_OPEN, kernel, iterations=1
            )

            # 寻找轮廓
            contours, _ = cv2.findContours(
                mask_clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )

            valid_mask = np.zeros_like(mask_clean)
            rust_blob_count = 0
            rust_pixel_sum = 0
            conf_sum = 0.0

            # 轮廓颜色 (亮绿色)
            contour_color = (0, 255, 0)

            for cnt in contours:
                area = cv2.contourArea(cnt)
                if area < 50:
                    continue

                rust_blob_count += 1
                rust_pixel_sum += area
                cv2.drawContours(valid_mask, [cnt], -1, 1, -1)

                # 计算置信度
                x, y, bw, bh = cv2.boundingRect(cnt)
                roi_prob = prob_map_full[y : y + bh, x : x + bw]
                roi_mask = mask_clean[y : y + bh, x : x + bw]
                blob_conf = (
                    float(np.mean(roi_prob[roi_mask > 0]))
                    if np.sum(roi_mask) > 0
                    else 0.0
                )
                conf_sum += blob_conf

                # --- 完美贴合视觉 ---
                # 1. 直接画轮廓线 (沿着锈蚀边缘画，而不是矩形)
                cv2.drawContours(annotated_bgr, [cnt], -1, contour_color, 2)

                # 2. 标签 (稍微往上一点)
                # 找轮廓的最上点作为标签位置
                topmost = tuple(cnt[cnt[:, :, 1].argmin()][0])
                label_txt = f"{blob_conf:.2f}"
                (t_w, t_h), _ = cv2.getTextSize(
                    label_txt, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
                )

                # 标签背景
                label_pos_y = max(0, topmost[1] - 5)
                cv2.rectangle(
                    annotated_bgr,
                    (topmost[0], label_pos_y - t_h - 2),
                    (topmost[0] + t_w, label_pos_y + 2),
                    contour_color,
                    -1,
                )
                # 文字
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

            if rust_blob_count > 0:
                # 红色填充
                color_mask = np.zeros_like(img_bgr)
                color_mask[valid_mask == 1] = [0, 0, 255]
                annotated_bgr = cv2.addWeighted(annotated_bgr, 1.0, color_mask, 0.35, 0)

            final_count = rust_blob_count
            final_area_ratio = float(rust_pixel_sum / (h * w))
            final_avg_conf = (
                float(conf_sum / rust_blob_count) if rust_blob_count > 0 else 0.0
            )

        # ================= YOLO 分支 =================
        elif m_type == "yolo":
            results = model.predict(img_bgr, conf=conf_thresh, verbose=False)
            res = results[0]
            annotated_bgr = res.plot()
            final_count = int(len(res.boxes))
            if final_count > 0:
                final_avg_conf = float(res.boxes.conf.mean())
                mask_canvas = np.zeros((h, w), dtype=np.uint8)
                for box in res.boxes.xyxy.cpu().numpy():
                    x1, y1, x2, y2 = map(int, box)
                    cv2.rectangle(mask_canvas, (x1, y1), (x2, y2), 1, -1)
                final_area_ratio = float(np.sum(mask_canvas) / (h * w))

        # 结果保存
        ts = time.strftime("%Y%m%d-%H%M%S")
        uid = uuid.uuid4().hex[:4]
        out_name = f"{ts}_{uid}_result.png"
        model_clean = os.path.basename(model_key).replace(".", "_")
        os.makedirs(os.path.join(OUTPUT_DIR, model_clean), exist_ok=True)
        out_path = os.path.join(OUTPUT_DIR, model_clean, out_name)
        cv2.imwrite(out_path, annotated_bgr)

        with open(
            os.path.join(WEB_DATA_DIR, "results.csv"), "a", newline="", encoding="utf-8"
        ) as f:
            csv.writer(f).writerow(
                [ts, file.filename, model_key, final_count, f"{final_area_ratio:.4f}"]
            )

        return jsonify(
            {
                "success": True,
                "filename": file.filename,
                "image_base64": _encode_base64(annotated_bgr),
                "metrics": {
                    "检测数量": final_count,
                    "面积比例": final_area_ratio,
                    "平均置信度": final_avg_conf,
                },
                "saved": {
                    "output": os.path.join(model_clean, out_name).replace("\\", "/")
                },
            }
        )

    except Exception as e:
        import traceback

        traceback.print_exc()
        return jsonify({"success": False, "message": str(e)}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000, debug=True)
