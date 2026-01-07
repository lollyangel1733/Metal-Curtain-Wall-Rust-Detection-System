package com.company.curtainwall.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import com.company.curtainwall.entity.BizDetectionTask;
import com.company.curtainwall.entity.BizTaskBatch;
import com.company.curtainwall.entity.SysAiModel;
import com.company.curtainwall.mapper.BizDetectionTaskMapper;
import com.company.curtainwall.mapper.BizTaskBatchMapper;
import com.company.curtainwall.service.BizDetectionTaskService;
import com.company.curtainwall.service.BizTaskBatchService;
import com.company.curtainwall.service.SysAiModelService;
import com.company.curtainwall.utils.FileStorageUtil;
import com.company.curtainwall.utils.PythonInferenceUtil;
import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.annotation.Lazy;
import org.springframework.scheduling.annotation.Async;
import org.springframework.security.core.context.SecurityContextHolder; // 【新增导入】
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

@Service
public class BizDetectionTaskServiceImpl extends ServiceImpl<BizDetectionTaskMapper, BizDetectionTask>
        implements BizDetectionTaskService {

    @Autowired
    private FileStorageUtil fileStorageUtil;

    @Autowired
    private PythonInferenceUtil pythonInferenceUtil;

    @Autowired
    private BizTaskBatchService batchService;

    @Autowired
    @Lazy
    private BizDetectionTaskService self;

    @Autowired
    private BizTaskBatchMapper batchMapper;

    @Autowired
    private SysAiModelService sysAiModelService;

    // =========================================================
    // 【新增】获取当前登录用户ID
    // =========================================================
    private Long getCurrentUserId() {
        try {
            // 假设你在 JwtAuthenticationFilter 中使用了 authentication.setDetails(userId)
            // 或者是使用了 CustomUserDetails
            Object details = SecurityContextHolder.getContext().getAuthentication().getDetails();
            if (details instanceof Long) {
                return (Long) details;
            }
            // 如果你用的是 CustomUserDetails 方案，这里应该是:
            // Object principal =
            // SecurityContextHolder.getContext().getAuthentication().getPrincipal();
            // if (principal instanceof CustomUserDetails) { return
            // ((CustomUserDetails)principal).getId(); }

        } catch (Exception e) {
            // ignore
        }
        // 如果未登录，抛出异常或返回 null (视业务需求而定)
        throw new RuntimeException("用户未登录或Token无效");
    }

    // 辅助方法：生成结果图片路径
    private String generateOutputPath(String inputPath) {
        int lastDot = inputPath.lastIndexOf('.');
        String base = inputPath.substring(0, lastDot);
        return base + "_detected.png";
    }

    // 辅助方法：根据 modelKey 解析真实文件路径
    private String resolveModelPath(String modelKey) {
        // 1. 尝试从数据库查找
        SysAiModel sysAiModel = sysAiModelService.getOne(new LambdaQueryWrapper<SysAiModel>()
                .eq(SysAiModel::getModelKey, modelKey)
                .last("LIMIT 1"));

        if (sysAiModel != null && sysAiModel.getFilePath() != null) {
            return sysAiModel.getFilePath();
        }

        // 2. 如果没找到，或者已经是路径（包含 / 或 \），则原样返回，作为兜底
        return modelKey;
    }

    private BizDetectionTask buildBaseTask(String model, String path, BigDecimal conf, BigDecimal iou, Integer imgsz,
            Integer maxDet) {
        BizDetectionTask task = new BizDetectionTask();
        task.setJobId("job_" + UUID.randomUUID().toString().replace("-", "").substring(0, 16));

        // 【修改】动态获取 userId
        task.setUserId(getCurrentUserId());

        task.setModelKey(model);
        task.setInputImagePath(path);
        task.setParamConf(conf != null ? conf : BigDecimal.valueOf(0.25));
        task.setParamIou(iou != null ? iou : BigDecimal.valueOf(0.45));
        task.setParamImgsz(imgsz != null ? imgsz : 640);
        task.setParamMaxDet(maxDet != null ? maxDet : 300);
        task.setCreatedAt(LocalDateTime.now());
        return task;
    }

    @Override
    public BizDetectionTask processSyncDetection(MultipartFile file, String model, BigDecimal conf, BigDecimal iou,
            Integer imgsz, Integer maxDet) throws IOException {
        String inputPath = fileStorageUtil.saveFile(file);
        String outputPath = generateOutputPath(inputPath);

        // buildBaseTask 内部已经调用 getCurrentUserId()
        BizDetectionTask task = buildBaseTask(model, inputPath, conf, iou, imgsz, maxDet);

        try {
            // 【修改】解析模型路径
            String realModelPath = resolveModelPath(model);

            JsonNode resultNode = pythonInferenceUtil.runInference(
                    inputPath,
                    realModelPath,
                    outputPath,
                    task.getParamConf(),
                    task.getParamIou(),
                    task.getParamImgsz(),
                    task.getParamMaxDet());

            if (resultNode.has("success") && resultNode.get("success").asBoolean()) {
                task.setStatus("done");
                task.setResultMetrics(resultNode.get("metrics"));
                task.setOutputImagePath(outputPath);
            } else {
                task.setStatus("error");
                task.setErrorMsg(resultNode.has("error") ? resultNode.get("error").asText() : "Unknown error");
            }
        } catch (Exception e) {
            task.setStatus("error");
            task.setErrorMsg(e.getMessage());
            e.printStackTrace();
        }

        task.setFinishedAt(LocalDateTime.now());
        this.save(task);
        return task;
    }

    @Override
    public String enqueueTask(MultipartFile file, String model, BigDecimal conf, BigDecimal iou, Integer imgsz,
            Integer maxDet) throws IOException {
        String inputPath = fileStorageUtil.saveFile(file);

        BizDetectionTask task = buildBaseTask(model, inputPath, conf, iou, imgsz, maxDet);
        task.setStatus("queued");
        this.save(task);

        self.processTaskAsync(task);

        return task.getJobId();
    }

    @Override // 记得在接口声明
    @Async
    public void processTaskAsync(BizDetectionTask task) {
        try {
            String outputPath = generateOutputPath(task.getInputImagePath());

            // 【修改】解析模型路径 (从 task.getModelKey() 获取，而不是 getModelName())
            String realModelPath = resolveModelPath(task.getModelKey());

            JsonNode resultNode = pythonInferenceUtil.runInference(
                    task.getInputImagePath(),
                    realModelPath,
                    outputPath,
                    task.getParamConf(),
                    task.getParamIou(),
                    task.getParamImgsz(),
                    task.getParamMaxDet());

            if (resultNode.has("success") && resultNode.get("success").asBoolean()) {
                task.setStatus("done");
                task.setResultMetrics(resultNode.get("metrics"));
                task.setOutputImagePath(outputPath);
            } else {
                task.setStatus("error");
                task.setErrorMsg(resultNode.has("error") ? resultNode.get("error").asText() : "Unknown Python error");
            }
        } catch (Exception e) {
            task.setStatus("error");
            task.setErrorMsg(e.getMessage());
        }
        task.setFinishedAt(LocalDateTime.now());
        this.updateById(task);

        if (task.getBatchId() != null) {
            BizTaskBatch batch = batchMapper.selectById(task.getBatchId());
            if (batch != null) {
                int newProcessedCount = batch.getProcessedCount() + 1;
                BizTaskBatch updateBatch = new BizTaskBatch();
                updateBatch.setId(batch.getId());
                updateBatch.setProcessedCount(newProcessedCount);

                if (newProcessedCount >= batch.getTotalCount()) {
                    updateBatch.setStatus("done");
                }
                batchMapper.updateById(updateBatch);
            }
        }
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public String processBatchUpload(MultipartFile[] files, String datasetName, String model, BigDecimal conf,
            BigDecimal iou) throws IOException {
        BizTaskBatch batch = new BizTaskBatch();
        String batchNo = "batch_" + System.currentTimeMillis();
        batch.setBatchNo(batchNo);

        // 【修改】动态获取 userId
        batch.setUserId(getCurrentUserId());

        batch.setName(datasetName != null && !datasetName.isEmpty() ? datasetName : "Dataset " + batchNo);
        batch.setTotalCount(files.length);
        batch.setProcessedCount(0);
        batch.setStatus("processing");
        batch.setCreatedAt(LocalDateTime.now());
        batch.setUpdatedAt(LocalDateTime.now());
        batchService.save(batch);

        // 注意：buildBaseTask 内部也会调用 getCurrentUserId，所以这里不用再传 userId
        // 但是在循环里，为了性能，最好把 userId 提出来，不过 buildBaseTask 封装了其他逻辑，暂且保持现状
        // 如果想优化，可以将 userId 作为参数传入 buildBaseTask

        List<BizDetectionTask> tasks = new ArrayList<>();
        for (MultipartFile file : files) {
            String path = fileStorageUtil.saveFile(file);
            BizDetectionTask task = buildBaseTask(model, path, conf, iou, 640, 300);
            task.setBatchId(batch.getId());
            task.setStatus("queued");
            tasks.add(task);
        }
        this.saveBatch(tasks);

        for (BizDetectionTask task : tasks) {
            self.processTaskAsync(task);
        }

        return batchNo;
    }
}