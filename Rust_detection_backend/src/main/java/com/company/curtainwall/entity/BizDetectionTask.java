package com.company.curtainwall.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import com.baomidou.mybatisplus.extension.handlers.JacksonTypeHandler;
import com.fasterxml.jackson.databind.JsonNode;
import lombok.Data;

import java.math.BigDecimal;
import java.time.LocalDateTime;

@Data
@TableName(value = "biz_detection_tasks", autoResultMap = true)
public class BizDetectionTask {
    @TableId(type = IdType.AUTO)
    private Long id;

    private String jobId;

    private Long batchId;

    private Long userId;

    private String modelKey;

    private String status; // queued, running, done, error

    private String inputImagePath;

    private String outputImagePath;

    private BigDecimal paramConf;

    private BigDecimal paramIou;

    private Integer paramImgsz;

    private Integer paramMaxDet;

    @TableField(typeHandler = JacksonTypeHandler.class)
    private JsonNode resultMetrics;

    private String errorMsg;

    private LocalDateTime createdAt;

    private LocalDateTime finishedAt;
}
