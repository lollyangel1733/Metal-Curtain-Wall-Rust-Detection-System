# 智慧金属幕墙锈蚀检测系统 (Metal Curtain Wall Rust Detection System)

本项目是一个基于深度学习的金属幕墙锈蚀检测系统，包含前端可视化界面、后端业务逻辑服务以及多种深度学习模型推理脚本。

## 技术栈

### 前端 (Frontend)

- **框架**: Nuxt 3 + Vue 3
- **语言**: TypeScript
- **可视化**: Chart.js
- **工具**: html2canvas, jspdf

### 后端 (Backend)

- **核心框架**: Spring Boot 3.2
- **语言**: Java 21
- **持久层**: MyBatis Plus
- **数据库**: MySQL
- **安全**: Spring Security + JWT

### 算法与模型 (AI & Model)

- **深度学习**: PyTorch, Ultralytics (YOLOv11)
- **计算机视觉**: OpenCV, DeepLab v3+
- **环境**: Python 3.8+

## 目录结构说明

```text
Rust_detection/
├── frontend/                     # [前端] Nuxt 3 + Vue 3 项目
│   ├── components/               # Vue 组件 (检测面板、图表、结果展示等)
│   ├── composables/              # 组合式函数 (API 交互、状态管理)
│   ├── pages/                    # 页面路由 (登录、检测主页、历史记录)
│   └── nuxt.config.ts            # 前端配置文件 (API 地址配置等)
│
├── Rust_detection_backend/       # [后端] Spring Boot 项目
│   ├── src/main/java/            # Java 源代码 (Controller, Service, Entity)
│   ├── src/main/resources/       # 配置文件 (application.yml, SQL 初始化脚本)
│   ├── scripts/                  # [核心] 后端实际调用的推理脚本 (inference.py, deeplabv3plus.py)
│   └── runs/                     # [后端] 运行时模型存放目录 (后端直接读取此处模型)
│
├── runs/                         # [模型仓库] 存放原始训练好的模型权重
│   ├── rust_yolo11n_train*/      # YOLOv11 训练模型
│   ├── rust_seg_v2/              # 分割模型
│   ├── rust_reg_classification/  # 分类/回归模型
│   └── deeplab_train/            # DeepLab 模型
│
├── scripts/                      # [开发工具] 训练与辅助脚本
│   ├── train.py                  # 模型训练脚本
│   ├── preprocess.py             # 数据预处理脚本
│   └── ...                       # 其他格式转换与增强脚本
│
└── requirements.txt              # Python 环境依赖清单
```

## 主要功能

1. **多模型智能检测**

   - **YOLOv11 系列**: 集成 Nano/Small 等多种规格的针对性训练模型，平衡速度与精度。
   - **DeepLab v3+**: 提供高精度的语义分割能力。
   - **混合推理**: 针对分类模型 (Classification)，系统自动执行"分类+分割"双模型推理，同时输出锈蚀等级标签和可视化分割图。

2. **可视化结果展示**

   - 实时显示检测后的标注图片。
   - 提供详细的指标数据：锈蚀斑点数量、锈蚀面积占比、平均置信度等。
   - 提供锈蚀程度检测功能（可选），区分轻度重度锈蚀
   - 支持报告生成与导出

3. **批量任务处理**

   - 支持批量上传图片进行异步检测。
   - 后端采用队列机制处理任务，前端实时轮询进度并更新状态。
   - 防止重复提交与结果去重显示。
   - 批量任务自动划分任务集，便于历史记录查询

4. **历史记录与管理**

   - 完整记录用户的检测历史，支持按批次查看。
   - 基于 JWT 的用户认证系统，确保数据安全。
   - **结构化存储**: 保存的用户记录拥有清晰的 images 文件夹结构，便于文件管理。
   - 支持模型热加载与数据库动态配置 (DatabaseInitializer)。
