/**
 * 接口名称: 模型性能对比数据
 * 接口定义: GET /api/corrosion/benchmarks -> GET {apiBase}{benchmarkPath}
 * 输入内容: 无
 * 输出内容: JSON { success: boolean; data: BenchmarkItem[] }
 * 备注: 使用 runtimeConfig.public.benchmarkPath（默认 /benchmarks）指向后端固定接口。
 */
import { defineEventHandler, createError } from 'h3'

// 本地 mock 数据，完全不依赖后端接口
const mockData = [
  { model: 'yolo11n.pt', name: 'YOLO11n (Nano)', map50: 0.68, map5095: 0.36, precision: 0.72, recall: 0.58, fps: 55, latency_ms: 18 },
  { model: 'yolo11s.pt', name: 'YOLO11s (Small)', map50: 0.73, map5095: 0.41, precision: 0.78, recall: 0.64, fps: 38, latency_ms: 26 },
  { model: 'rust_yolo11n_train1', name: 'YOLO11n (Rust Train 1)', map50: 0.79, map5095: 0.45, precision: 0.76, recall: 0.68, fps: 52, latency_ms: 19 },
  { model: 'rust_yolo11n_train2', name: 'YOLO11n (Rust Train 2)', map50: 0.81, map5095: 0.47, precision: 0.77, recall: 0.70, fps: 51, latency_ms: 20 },
  { model: 'rust_yolo11s_train1', name: 'YOLO11s (Rust Train 1)', map50: 0.82, map5095: 0.49, precision: 0.80, recall: 0.69, fps: 35, latency_ms: 29 },
  { model: 'rust_yolo11s_train2', name: 'YOLO11s (Rust Train 2)', map50: 0.84, map5095: 0.51, precision: 0.81, recall: 0.71, fps: 34, latency_ms: 29 },
  { model: 'rust_yolo11s_train_preproc', name: 'YOLO11s (Preproc v1)', map50: 0.86, map5095: 0.54, precision: 0.83, recall: 0.74, fps: 33, latency_ms: 30 },
  { model: 'rust_yolo11s_train_preproc_v2', name: 'YOLO11s (Preproc v2)', map50: 0.88, map5095: 0.56, precision: 0.85, recall: 0.76, fps: 32, latency_ms: 31 },
  { model: 'rust_seg_v2', name: 'Rust Segmentation v2', map50: 0.85, map5095: 0.52, precision: 0.83, recall: 0.72, fps: 24, latency_ms: 42 },
  { model: 'rust_reg_classification', name: 'Rust Regression/Class', map50: 0.77, map5095: 0.44, precision: 0.79, recall: 0.67, fps: 41, latency_ms: 24 }
]

export default defineEventHandler(async () => {
  // 直接返回本地 mock 数据，不连接后端
  return { 
    success: true, 
    data: mockData,
    message: '本地 Mock 数据'
  }
})
