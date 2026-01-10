package com.company.curtainwall.controller;

import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.company.curtainwall.common.ApiResponse;
import com.company.curtainwall.entity.BizDetectionTask;
import com.company.curtainwall.entity.BizTaskBatch;
import com.company.curtainwall.service.BizDetectionTaskService;
import com.company.curtainwall.service.BizTaskBatchService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.security.core.context.SecurityContextHolder; // 【新增导入】
import org.springframework.web.bind.annotation.*;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

@RestController
@RequestMapping("/corrosion/history")
public class HistoryController {

    @Autowired
    private BizDetectionTaskService taskService;

    @Autowired
    private BizTaskBatchService batchService;

    // =========================================================
    // 【新增】获取当前登录用户ID (与 Service 层逻辑一致)
    // =========================================================
    private Long getCurrentUserId() {
        try {
            // 方案 B：直接从 Authentication Details 中获取
            Object details = SecurityContextHolder.getContext().getAuthentication().getDetails();
            if (details instanceof Long) {
                return (Long) details;
            }
        } catch (Exception e) {
            // ignore
        }
        throw new RuntimeException("用户未登录或Token无效");
    }

    /**
     * 6.1 获取检测历史列表
     */
    @GetMapping
    public ApiResponse<?> getHistoryList(
            @RequestParam(defaultValue = "1") int page,
            @RequestParam(defaultValue = "10") int limit,
            @RequestParam(defaultValue = "all") String type) {

        Long userId = getCurrentUserId(); // 【修改】动态获取

        Map<String, Object> responseData = new HashMap<>();
        responseData.put("page", page);
        List<Map<String, Object>> allRecords = new ArrayList<>();

        // 1. 如果需要批次记录 (type=batch 或 all)
        if ("batch".equals(type) || "all".equals(type)) {
            List<BizTaskBatch> batches = batchService.lambdaQuery()
                    .eq(BizTaskBatch::getUserId, userId) // 【修改】使用动态ID
                    .orderByDesc(BizTaskBatch::getCreatedAt)
                    .list();

            for (BizTaskBatch batch : batches) {
                Map<String, Object> map = new HashMap<>();
                map.put("type", "batch");
                map.put("batch_no", batch.getBatchNo());
                map.put("name", batch.getName());
                map.put("status", batch.getStatus());
                map.put("total_count", batch.getTotalCount());
                map.put("processed_count", batch.getProcessedCount());
                map.put("created_at", batch.getCreatedAt());
                List<String> thumbUrls = taskService.lambdaQuery()
                        .eq(BizDetectionTask::getBatchId, batch.getId())
                        .select(BizDetectionTask::getInputImagePath)
                        .last("LIMIT 3")
                        .list()
                        .stream()
                        .map(BizDetectionTask::getInputImagePath)
                        .collect(Collectors.toList());

                map.put("thumbnail_urls", thumbUrls);
                allRecords.add(map);
            }
        }

        // 2. 如果需要单次记录 (type=single 或 all)
        if ("single".equals(type) || "all".equals(type)) {
            List<BizDetectionTask> tasks = taskService.lambdaQuery()
                    .eq(BizDetectionTask::getUserId, userId) // 【修改】使用动态ID
                    .isNull(BizDetectionTask::getBatchId)
                    .orderByDesc(BizDetectionTask::getCreatedAt)
                    .list();

            for (BizDetectionTask task : tasks) {
                Map<String, Object> map = new HashMap<>();
                map.put("type", "single");
                map.put("job_id", task.getJobId());
                map.put("status", task.getStatus());
                map.put("model", task.getModelName());
                map.put("created_at", task.getCreatedAt());
                if (task.getResultMetrics() != null) {
                    map.put("result_preview", task.getResultMetrics());
                }
                allRecords.add(map);
            }
        }

        // 3. 内存排序 + 分页
        allRecords.sort((o1, o2) -> {
            String t1 = o1.get("created_at").toString();
            String t2 = o2.get("created_at").toString();
            return t2.compareTo(t1);
        });

        int total = allRecords.size();
        int fromIndex = (page - 1) * limit;
        int toIndex = Math.min(fromIndex + limit, total);

        List<Map<String, Object>> pagedList = new ArrayList<>();
        if (fromIndex < total) {
            pagedList = allRecords.subList(fromIndex, toIndex);
        }

        responseData.put("total", total);
        responseData.put("list", pagedList);

        return ApiResponse.success(responseData);
    }

    /**
     * 6.2 获取批次详情
     */
    @GetMapping("/corrosion/batches/{batchNo}")
    public ApiResponse<?> getBatchDetails(
            @PathVariable String batchNo,
            @RequestParam(required = false) String status) {

        Long userId = getCurrentUserId(); // 【修改】动态获取

        // 1. 查询批次信息
        BizTaskBatch batch = batchService.lambdaQuery()
                .eq(BizTaskBatch::getBatchNo, batchNo)
                .eq(BizTaskBatch::getUserId, userId) // 【修改】安全校验
                .one();

        if (batch == null) {
            return ApiResponse.error("未找到指定批次");
        }

        // 2. 查询该批次下的所有子任务
        QueryWrapper<BizDetectionTask> taskQuery = new QueryWrapper<>();
        taskQuery.eq("batch_id", batch.getId());

        if (status != null && !status.isEmpty()) {
            taskQuery.eq("status", status);
        }

        List<BizDetectionTask> taskList = taskService.list(taskQuery);

        // 3. 组装响应数据
        Map<String, Object> batchInfo = new HashMap<>();
        batchInfo.put("batch_no", batch.getBatchNo());
        batchInfo.put("name", batch.getName());
        batchInfo.put("status", batch.getStatus());
        batchInfo.put("progress", batch.getProcessedCount() + "/" + batch.getTotalCount());
        batchInfo.put("created_at", batch.getCreatedAt());

        List<Map<String, Object>> tasks = taskList.stream().map(t -> {
            Map<String, Object> map = new HashMap<>();
            map.put("job_id", t.getJobId());

            String inputPath = t.getInputImagePath();
            map.put("input_image", inputPath != null ? inputPath.replace("\\", "/") : null);

            String outputPath = t.getOutputImagePath();
            map.put("output_image", outputPath != null ? outputPath.replace("\\", "/") : null);

            map.put("status", t.getStatus());

            if (t.getResultMetrics() != null) {
                map.put("metrics", t.getResultMetrics());
            }
            if (t.getErrorMsg() != null) {
                map.put("error_msg", t.getErrorMsg());
            }
            return map;
        }).collect(Collectors.toList());

        Map<String, Object> data = new HashMap<>();
        data.put("batch_info", batchInfo);
        data.put("tasks", tasks);

        return ApiResponse.success(data);
    }
}