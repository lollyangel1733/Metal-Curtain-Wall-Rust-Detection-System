# 开发人员 B 任务清单：检测业务与历史记录

## 1. 检测核心 (Detection Core)
**目标**: 实现图片上传处理及任务状态管理。

- [ ] **创建 Service/Controller**
    - [ ] `BizDetectionTaskService` / `BizDetectionTaskServiceImpl`
    - [ ] `BizTaskBatchService` / `BizTaskBatchServiceImpl`
    - [ ] `DetectionController`
- [ ] **同步检测接口** (`POST /detect`)
    - [ ] 接收 `MultipartFile` 图片。
    - [ ] **Mock 阶段**: 暂时不调用真实 AI 模型，接收图片后保存到本地/对象存储，随机生成一个 JSON 结果返回。
    - [ ] 保存任务记录到 `biz_detection_tasks` (状态: done)。
- [ ] **异步任务接口** (`POST /detect/enqueue`)
    - [ ] 接收图片并保存。
    - [ ] 创建任务记录 (状态: queued)。
    - [ ] 返回 `job_id`。
- [ ] **任务状态查询** (`GET /jobs/{jobId}`)
    - [ ] 根据 `job_id` 查询任务状态和结果。

## 2. 批量处理 (Batch Processing)
**目标**: 处理数据集上传和批量任务创建。

- [ ] **批量提交接口** (`POST /detect/batch`)
    - [ ] 接收多文件或 ZIP 包。
    - [ ] 创建 `biz_task_batches` 记录。
    - [ ] 遍历文件创建对应的 `biz_detection_tasks` 记录 (关联 `batch_id`)。
    - [ ] 更新 Batch 的 `total_count`。

## 3. 历史记录 (History)
**目标**: 展示检测历史。

- [ ] **历史列表接口** (`GET /history`)
    - [ ] 支持分页 (`page`, `limit`)。
    - [ ] 支持 `type` 参数筛选 (single/batch/all)。
    - [ ] 动态构建查询条件 (MyBatis-Plus `Page` + `QueryWrapper`)。
- [ ] **批次详情接口** (`GET /history/batches/{batchNo}`)
    - [ ] 查询 Batch 基本信息。
    - [ ] 查询该 Batch 下的所有 Task 列表。
