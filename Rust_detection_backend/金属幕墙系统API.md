### 1. 基础说明 (Base Info)

- **Base URL** : `http://127.0.0.1:8000` (默认后端地址，可通过前端环境变量 `NUXT_PUBLIC_API_BASE` 配置)
- **认证方式** : 所有受保护接口需在 Request Header 中携带 JWT Token
- `Authorization: Bearer <token>`
- **通用响应格式** :

```json
  {
    "success": true,   // 业务状态 (true成功, false失败)
    "message": "...",  // 提示信息(可选)
    "data": { ... }    // 业务数据(可选，部分接口直接展平在根对象)
  }

```

---

### 2. 认证模块 (Authentication)

该模块负责用户的注册、登录及状态管理。

### 2.1 用户注册 (Register)

- **URL** : `/auth/register`
- **Method** : `POST`
- **Request Body** :

```json
{
  "username": "User123", // 必填
  "password": "passWord!", // 必填
  "confirm": "passWord!" // 选填，前端校验一致性
}
```

- **Response** :

```json
{
  "success": true,
  "message": "注册成功",
  "token": "eyJhbGciOi...", // JWT Token
  "user": {
    // 用户信息对象
    "id": "1",
    "username": "User123",
    "role": "user"
  }
}
```

### 2.2 用户登录 (Login)

- **URL** : `/auth/login`
- **Method** : `POST`
- **Request Body** :

```json
{
  "username": "User123",
  "password": "passWord!"
}
```

- **Response** :

```json
{
  "success": true,
  "message": "登录成功",
  "token": "eyJhbGciOi...",
  "user": {
    "id": "1",
    "username": "User123",
    "role": "user"
  }
}
```

### 2.3 获取当前用户信息 (Profile)

- **URL** : `/auth/profile`
- **Method** : `GET`
- **Auth** : Required (`Authorization: Bearer <token>`)
- **Response** :_(注：若 Token 无效或过期，应返回 HTTP 401)_

```json
{
  "success": true,
  "user": {
    "id": "1",
    "username": "User123",
    "role": "user"
  }
}
```

### 2.4 退出登录 (Logout)

- **URL** : `/auth/logout`
- **Method** : `POST`
- **Auth** : Required
- “前端退出仅清本地会话，后端登出接口可选调用”
- **Response** :

```json
{
  "success": true,
  "message": "已退出登录"
}
```

---

### 3. 未登录可用资源 (Public Resources)

无需 Token 即可访问的基础配置数据。

### 3.1 获取模型列表 (Models)

- **URL** : `/models`_(前端路径 `/api/corrosion/models` 会转发至此)_
- **Method** : `GET`
- **Response** :

```json
{
  "success": true,
  "models": [
    { "key": "yolo11n.pt", "name": "YOLO11n (Nano)" },
    { "key": "yolo11s.pt", "name": "YOLO11s (Small)" },
    {
      "key": "runs/rust_seg_v2/weights/best.pt",
      "name": "Rust Segmentation V2"
    }
  ]
}
```

### 3.2 获取性能对比数据 (Benchmarks)

- **URL** : `/benchmarks` (或 `/api/benchmarks`)
  _(前端路径 `/api/corrosion/benchmarks` 会转发至此)_
- **Method** : `GET`
- **Response** :

```json
{
  "success": true,
  "data": [
    {
      "model": "yolo11s.pt",
      "name": "yolo11s (base)",
      "map50": 0.73,
      "map5095": 0.41,
      "precision": 0.78,
      "recall": 0.64,
      "fps": 38,
      "latency_ms": 26
    }
    // ... 更多模型项
  ]
}
```

---

### 4. 锈蚀检测业务模块 (Corrosion Detection)

核心业务功能，需用户登录后操作。

### 4.1 同步检测 (Sync Detect)

直接上传图片并等待返回检测结果（适用于小文件或快速模型）。

- **URL** : /detect*(前端路径 /api/corrosion/detect 会转发至此)*
- **Method** : `POST`
- **Auth** : Required
- **Content-Type** : multipart/form-data
- **Request Body (FormData)** :
- file: (Binary) 图片文件
- model: (String) 模型 Key (如 [yolo11n.pt](http://yolo11n.pt))
- conf: (Number) 置信度阈值 (默认 0.25)
- iou: (Number) IOU 阈值 (默认 0.45)
- imgsz: (Number) 图像尺寸 (默认 640)
- max_det: (Number) 最大检测目标数 (默认 300) `<font color="green">` **(新增)** `</font>`
- **Response** :

```json
{
  "success": true,
  "image_base64": "base64,...",
  "metrics": {
    "count": 5,
    "area_ratio": 0.032,
    "avg_conf": 0.85,
    "classification": { "label": "moderate", "confidence": 0.92 },
    "rust_analysis": {
      "corrosion_count": 3,
      "stain_count": 2,
      "corrosion_area_ratio": 0.021,
      "stain_area_ratio": 0.011,
      "weighted_area_ratio": 0.045,
      "safety_score": 72,
      "aesthetic_score": 68,
      "severity_distribution": { "light": 1, "moderate": 3, "severe": 1 },
      "estimated_repair_cost_per_m2": { "min": 480, "max": 1400, "unit": "CNY" },
      "estimated_repair_days": { "min": 5, "max": 10 }
    }
  },
  "params": {
    "model": "yolo11n.pt",
    "conf": 0.25,
    "iou": 0.45,
    "imgsz": 640,
    "max_det": 300
  }
}
```

> **`rust_analysis` 字段说明（新增）**
>
> | 字段 | 类型 | 描述 |
> |------|------|------|
> | `corrosion_count` | int | 锈蚀（影响结构安全）区域数量 |
> | `stain_count` | int | 锈斑（影响美观）区域数量 |
> | `corrosion_area_ratio` | float | 锈蚀区域面积占比 (0-1) |
> | `stain_area_ratio` | float | 锈斑区域面积占比 (0-1) |
> | `weighted_area_ratio` | float | 加权面积占比（轻度×1.0, 中度×2.0, 重度×3.0）|
> | `safety_score` | int | 安全评分 (0-100, 越高越安全) |
> | `aesthetic_score` | int | 美观评分 (0-100, 越高越美观) |
> | `severity_distribution` | object | 严重程度分布 `{light, moderate, severe}` |
> | `estimated_repair_cost_per_m2` | object | 预估维修成本 `{min, max, unit}` (CNY/m²) |
> | `estimated_repair_days` | object | 预估维修工期 `{min, max}` (天/100m²) |

### 4.2 提交异步任务 (Enqueue Job)

提交检测任务进入队列，立即返回任务 ID（适用于大批量或慢速模型）。

- **URL** : /detect/enqueue*(前端路径 /api/corrosion/enqueue 会转发至此)*
- **Method** : `POST`
- **Auth** : Required
- **Content-Type** : multipart/form-data
- **Request Body (FormData)** :
- file: (Binary) 图片文件
- model: (String) 模型 Key
- conf: (Number) 置信度阈值 (默认 0.25)
- iou: (Number) IOU 阈值 (默认 0.45) `<font color="green">` **(新增)** `</font>`
- imgsz: (Number) 图像尺寸 (默认 640) `<font color="green">` **(新增)** `</font>`
- max_det: (Number) 最大检测目标数 (默认 300) `<font color="green">` **(新增)** `</font>`
- **Response** :

```json
{
  "success": true,
  "job_id": "job_1703059200123",
  "status": "pending"
}
```

### 4.3 查询任务状态/结果 (Get Job)

轮询获取异步任务的执行进度或最终结果。

- **URL** : `/jobs/{jobId}`_(前端路径 `/api/corrosion/jobs/{jobId}` 会转发至此)_
- **Method** : `GET`
- **Auth** : Required
- status: "queued" | "running" | "done" | "error"
- **Response (处理中)** :

```json
{
  "job_id": "job_1703059200123",
  "status": "running" // 或 "queued"
}
```

- **Response (已完成)** :

```json
  {
    "job_id": "job_1703059200123",
    "status": "done",
    "result": {
  	  "success": true,
      "image_base64": "...",
      "metrics": { ... },
      "params": { ... }
    }
  }

```

- **Response (失败)** :

```json
{
  "job_id": "job_1703059200123",
  "status": "error",
  "message": "Image decode error"
}
```

## 5. 批量检测业务 (Batch Detection)

### 5.1 提交数据集检测 (Submit Batch)

支持用户一次性上传多张图片或一个压缩包，系统将自动拆分为多个子任务进行处理。

- **URL** : `/detect/batch`
- **Method** : `POST`
- **Auth** : Required
- **Content-Type** : `multipart/form-data`

  **Request Body (FormData)** :

| 字段           | 类型     | 必填 | 描述                                                    |
| -------------- | -------- | ---- | ------------------------------------------------------- |
| `files`        | Binary[] | Y    | 图片文件列表 (支持多选) 或 单个 `.zip`文件              |
| `dataset_name` | String   | N    | 数据集名称 (如 "2023-10-27 北塔楼外墙")，若空则自动生成 |
| `model`        | String   | Y    | 模型 Key                                                |
| `conf`         | Number   | N    | 置信度 (Default: 0.25)                                  |
| `iou`          | Number   | N    | IOU (Default: 0.45)                                     |

**Response** :

```
{
  "success": true,
  "data": {
    "batch_no": "batch_20231027_a1b2c3d4",
    "total_files": 50,
    "status": "processing",
    "message": "已接收 50 张图片，开始后台处理"
  }
}

```

> 实现逻辑: 后端接收文件 -> 创建 biz_task_batches 记录 -> 遍历文件创建 biz_detection_tasks 记录 (状态 queued, 关联 batch_id) -> 将任务推入消息队列。

## 6. 历史记录查询 (History & Logs)

### 6.1 获取检测历史列表 (Get History List)

支持分页查询，并可通过 `type` 参数区分“单次检测”和“批量数据集”。

- **URL** : `/history`
- **Method** : `GET`
- **Auth** : Required

  **Query Parameters** :

| 参数名  | 类型   | 必填 | 描述              |
| ------- | ------ | ---- | ----------------- |
| `page`  | Int    | N    | 页码，默认 1      |
| `limit` | Int    | N    | 每页数量，默认 10 |
| `type`  | String | N    | 筛选类型:         |

- `single`: 仅单图任务 (batch_id IS NULL)
- `batch`: 仅批次记录 (查询 biz_task_batches)
- `all`: (默认) 混合显示 |

  **Response (Example type=batch)** :

```
{
  "success": true,
  "data": {
    "page": 1,
    "total": 5,
    "list": [
      {
        "type": "batch",
        "batch_no": "batch_20231027_xxxx",
        "name": "2023-10-27 北塔楼外墙",
        "status": "done",
        "total_count": 50,
        "processed_count": 50,
        "created_at": "2023-10-27T10:00:00Z",
        "thumbnail_urls": ["/uploads/img1_thumb.jpg", "/uploads/img2_thumb.jpg"] // 可选：预览图
      },
      {
        "type": "batch",
        "batch_no": "batch_20231026_yyyy",
        "name": "测试数据集A",
        "status": "processing",
        "total_count": 100,
        "processed_count": 45,
        "created_at": "2023-10-26T14:30:00Z"
      }
    ]
  }
}

```

**Response (Example type=single)** :

```
{
  "success": true,
  "data": {
    "page": 1,
    "total": 120,
    "list": [
      {
        "type": "single",
        "job_id": "job_170305...",
        "status": "done",
        "model": "yolo11n.pt",
        "created_at": "2023-10-27T11:05:00Z",
        "result_preview": { "rust_count": 3 }
      }
      // ...
    ]
  }
}

```

### 6.2 获取批次详情 (Get Batch Details)

点击某个批次历史记录后，查看该批次下所有图片的检测结果。

- **URL** : `/history/batches/{batchNo}`
- **Method** : `GET`
- **Auth** : Required

  **Query Parameters** :

- `status`: 可选，筛选 (e.g., 只看 `error` 的图片)

  **Response** :

```
{
  "success": true,
  "data": {
    "batch_info": {
      "batch_no": "batch_20231027_xxxx",
      "name": "2023-10-27 北塔楼外墙",
      "progress": "50/50",
      "status": "done"
    },
    "tasks": [
      {
        "job_id": "job_sub_1",
        "input_image": "/uploads/batch_01/001.jpg",
        "output_image": "/outputs/batch_01/001_res.jpg",
        "status": "done",
        "metrics": { "count": 2, "max_conf": 0.88 }
      },
      {
        "job_id": "job_sub_2",
        "input_image": "/uploads/batch_01/002.jpg",
        "status": "error",
        "error_msg": "Image format not supported"
      }
      // ...
    ]
  }
}

```
