<!--
组件名称：CorrosionPanel
功能说明：锈蚀检测前端界面（上传、参数、结果），通过 Nuxt API 代理调用 Flask 后端。
-->
<template>
  <div class="stack">
    <template v-if="viewMode === 'performance'">
      <div class="page-card" style="background: var(--card);">
        <h3 class="card-title">多模型性能对比</h3>
        <p class="card-sub">依据离线评测结果显示，便于挑选最佳模型。</p>
        <CorrosionDetectionModelCompare />
      </div>
    </template>

    <template v-else>
      <div class="top-row">
        <div class="page-card" style="background: var(--card);">
          <h3 class="card-title">上传</h3>
          <p class="card-sub">选择图片并开始检测，支持多张顺序处理。</p>
          <div class="upload-panel">
            <div class="upload-actions">
              <label class="btn">
                <input type="file" accept="image/*" multiple hidden @change="onFilesChange" />
                选择图像
              </label>
              <div class="progress-text">{{ progressText }}</div>
              <div class="action-row">
                <button class="btn" :disabled="busy || !files.length" @click="startDetect">逐张检测</button>
                <button class="btn secondary" :disabled="busy || !files.length" @click="startQueue">合并检测</button>
                <button class="ghost-btn" @click="goHistory">历史记录</button>
                <button class="ghost-btn" @click="goLogs">日志</button>
                <span v-if="busy" class="muted">处理中...</span>
              </div>
            </div>
            <div class="thumb-row" v-if="visibleGallery.length || inputPreviewSrc">
              <div class="thumb current" :class="{ active: !visibleGallery.length }" v-if="inputPreviewSrc">
                <img :src="inputPreviewSrc" alt="输入预览" />
                <div class="thumb-label">当前输入</div>
              </div>
              <div v-for="item in visibleGallery" :key="item.id" class="thumb" @click="selectThumb(item)">
                <img :src="item.output" :alt="item.filename" />
                <div class="thumb-label">{{ item.filename }}</div>
              </div>
            </div>
          </div>
        </div>
        <div class="page-card" style="background: var(--card);">
          <h3 class="card-title">参数</h3>
          <p class="card-sub">选择模型与阈值。</p>
          <div class="param-grid">
            <div class="param-block full">
              <div class="param-label">模型</div>
              <select v-model="params.model" class="param-input">
                <option v-for="m in models" :key="m.key" :value="m.key">{{ m.name }}</option>
              </select>
            </div>
            <div class="param-block">
              <div class="param-label">置信度 (conf)</div>
              <input v-model.number="params.conf" type="number" min="0" max="1" step="0.01" class="param-input" />
            </div>
            <div class="param-block">
              <div class="param-label">IOU 阈值 (iou)</div>
              <input v-model.number="params.iou" type="number" min="0" max="1" step="0.01" class="param-input" />
            </div>
            <div class="param-block">
              <div class="param-label">输入尺寸 (imgsz)</div>
              <input v-model.number="params.imgsz" type="number" min="320" max="1536" step="32" class="param-input" />
            </div>
            <div class="param-block">
              <div class="param-label">最大检测数 (max_det)</div>
              <input v-model.number="params.max_det" type="number" min="1" max="1000" step="1" class="param-input" />
            </div>
          </div>
        </div>
      </div>

      <div class="page-card" style="background: var(--card);">
        <div class="results-header">
          <div>
            <h3 class="card-title">结果预览</h3>
            <p class="card-sub">输入/输出对比与统计指标。</p>
          </div>
          <div class="link-row">
            <button type="button" class="ghost-btn" @click="handleExport" :disabled="!visibleGallery.length">导出报告</button>
            <button type="button" class="ghost-btn" @click="goHistory">历史记录</button>
            <button type="button" class="ghost-btn" @click="goLogs">日志</button>
          </div>
        </div>
        <div class="preview-pair">
          <div class="preview-box">
            <div class="preview-title">输入图</div>
            <div class="preview-content">
              <img v-if="inputPreviewSrc" :src="inputPreviewSrc" alt="输入图" />
              <div v-else class="placeholder-box">等待选择图片</div>
            </div>
          </div>
          <div class="preview-box">
            <div class="preview-title">输出（标注结果）</div>
            <div class="preview-content">
              <img v-if="previewSrc" :src="previewSrc" alt="检测结果" />
              <div v-else class="placeholder-box">等待检测结果</div>
            </div>
          </div>
        </div>
        <div class="metrics-row">
          <div class="placeholder-box">检测数量: {{ metrics.count ?? '-' }}</div>
          <div class="placeholder-box">面积比例: {{ formatRatio(metrics.area_ratio) }}</div>
          <div class="placeholder-box">平均置信度: {{ formatConf(metrics.avg_conf) }}</div>
        </div>
        <div v-if="metrics.classification" class="metrics-row">
          <div class="placeholder-box classification-result">
            分类结果: {{ formatClassificationLabel(metrics.classification.label) }}
          </div>
          <div class="placeholder-box classification-conf">
            分类置信度: {{ formatConf(metrics.classification.confidence) }}
          </div>
        </div>
        <div class="metrics-row">
          <div class="placeholder-box">模型: {{ lastParams.model }}</div>
          <div class="placeholder-box">置信度/IOU: {{ lastParams.conf }} / {{ lastParams.iou }}</div>
          <div class="placeholder-box">输入尺寸/最大检测数: {{ lastParams.imgsz }} / {{ lastParams.max_det }}</div>
        </div>

        <!-- 锈蚀深度分析结果 -->
        <div v-if="metrics.rust_analysis" class="rust-analysis-section">
          <h4 class="section-title">工程评估分析</h4>
          <div class="score-row">
            <div class="score-card safety" :class="scoreLevel(metrics.rust_analysis.safety_score)">
              <div class="score-label">安全评分</div>
              <div class="score-value">{{ metrics.rust_analysis.safety_score }}</div>
              <div class="score-hint">{{ scoreLevelText(metrics.rust_analysis.safety_score) }}</div>
            </div>
            <div class="score-card aesthetic" :class="scoreLevel(metrics.rust_analysis.aesthetic_score)">
              <div class="score-label">美观评分</div>
              <div class="score-value">{{ metrics.rust_analysis.aesthetic_score }}</div>
              <div class="score-hint">{{ scoreLevelText(metrics.rust_analysis.aesthetic_score) }}</div>
            </div>
          </div>
          <div class="metrics-row">
            <div class="placeholder-box type-corrosion">
              锈蚀(影响安全): {{ metrics.rust_analysis.corrosion_count }} 处
              ({{ formatRatio(metrics.rust_analysis.corrosion_area_ratio) }})
            </div>
            <div class="placeholder-box type-stain">
              锈斑(影响美观): {{ metrics.rust_analysis.stain_count }} 处
              ({{ formatRatio(metrics.rust_analysis.stain_area_ratio) }})
            </div>
            <div class="placeholder-box">
              加权面积比: {{ formatRatio(metrics.rust_analysis.weighted_area_ratio) }}
            </div>
          </div>
          <div class="metrics-row">
            <div class="placeholder-box severity-light">
              轻度: {{ metrics.rust_analysis.severity_distribution.light }} 处
            </div>
            <div class="placeholder-box severity-moderate">
              中度: {{ metrics.rust_analysis.severity_distribution.moderate }} 处
            </div>
            <div class="placeholder-box severity-severe">
              重度: {{ metrics.rust_analysis.severity_distribution.severe }} 处
            </div>
          </div>
          <div class="metrics-row" v-if="metrics.rust_analysis.estimated_repair_cost_per_m2.max > 0">
            <div class="placeholder-box cost-box">
              预估维修成本: {{ metrics.rust_analysis.estimated_repair_cost_per_m2.min }}
              ~ {{ metrics.rust_analysis.estimated_repair_cost_per_m2.max }}
              {{ metrics.rust_analysis.estimated_repair_cost_per_m2.unit }}/m²
            </div>
            <div class="placeholder-box cost-box">
              预估维修工期: {{ metrics.rust_analysis.estimated_repair_days.min }}
              ~ {{ metrics.rust_analysis.estimated_repair_days.max }} 天
            </div>
          </div>
        </div>
      </div>

      <div
        v-if="visibleGallery.length > 1"
        class="page-card"
        style="background: var(--card);"
      >
        <h3 class="card-title">数据分析</h3>
        <p class="card-sub">基于当前检测结果的统计图表。</p>
        <CorrosionDetectionCorrosionCharts
          ref="chartsRef"
          :items="visibleGallery"
        />
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref, computed } from 'vue'
import { useCorrosion } from '~/composables/useCorrosion'
import { generatePDFReport } from '~/utils/pdfExport'

const chartsRef = ref<any>(null)
const props = defineProps<{ viewMode?: 'performance' | 'detect' }>()
const emit = defineEmits<{ (e: 'update:viewMode', v: 'performance' | 'detect'): void }>()
const internalView = ref<'performance' | 'detect'>(props.viewMode || 'performance')
const viewMode = computed({
  get: () => props.viewMode ?? internalView.value,
  set: (v: 'performance' | 'detect') => {
    internalView.value = v
    emit('update:viewMode', v)
  }
})

const {
  models,
  fetchModels,
  files,
  setFiles,
  params,
  busy,
  metrics,
  previewSrc,
  inputPreviewSrc,
  lastParams,
  progressText,
  gallery,
  startDetect,
  startQueue,
  currentBatchId
} = useCorrosion()

const router = useRouter()
const goHistory = () => router.push('/corrosion/history')
const goLogs = () => router.push('/corrosion/logs')

const handleExport = async () => {
  if (!visibleGallery.value.length) return
  let chartImages = undefined
  if (visibleGallery.value.length > 1 && chartsRef.value) {
    chartImages = chartsRef.value.getChartImages()
  }
  await generatePDFReport(visibleGallery.value, chartImages)
}

const onFilesChange = (e: Event) => {
  const input = e.target as HTMLInputElement
  if (input.files) {
    setFiles(Array.from(input.files))
  }
}

onMounted(() => {
  fetchModels()
})

const latestBatchId = computed(() => {
  if (currentBatchId.value) return currentBatchId.value
  const first = gallery.value[0]
  if (first?.batchId) return first.batchId
  return gallery.value.length ? '__legacy__' : ''
})

const visibleGallery = computed(() => {
  const bid = latestBatchId.value
  if (!bid) return []
  if (bid === '__legacy__') return gallery.value
  return gallery.value.filter((g) => g.batchId === bid)
})

const selectThumb = (item: typeof gallery.value[number]) => {
  if (!item) return
  previewSrc.value = item.output
  inputPreviewSrc.value = item.input
  metrics.value = item.metrics
  lastParams.value = item.params
  if (item.batchId) currentBatchId.value = item.batchId
}

const formatRatio = (v?: number) => (typeof v === 'number' ? `${(v * 100).toFixed(2)}%` : '-')
const formatConf = (v?: number) => (typeof v === 'number' ? `${(v * 100).toFixed(1)}%` : '-')
const formatClassificationLabel = (label: string) => {
  const labelMap: Record<string, string> = {
    'light': '轻度锈蚀',
    'moderate': '中度锈蚀',
    'severe': '重度锈蚀',
    'none': '无锈蚀'
  }
  return labelMap[label] || label
}

const scoreLevel = (score: number) => {
  if (score >= 80) return 'level-good'
  if (score >= 60) return 'level-warning'
  return 'level-danger'
}

const scoreLevelText = (score: number) => {
  if (score >= 80) return '良好'
  if (score >= 60) return '需关注'
  return '需维修'
}
</script>

<style scoped>
.stack {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.top-row {
  display: grid;
  grid-template-columns: 1.3fr 1fr;
  gap: 12px;
}
.upload-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.upload-actions {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.action-row {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
}
.progress-text {
  color: var(--muted);
  font-size: 13px;
}
.text-link {
  color: var(--accent);
  font-size: 13px;
}
.ghost-btn {
  padding: 8px 12px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: transparent;
  color: var(--accent);
  font-size: 13px;
}
.muted {
  color: var(--muted);
  font-size: 13px;
}
.thumb-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 10px;
}
.thumb {
  position: relative;
  border: 1px solid var(--border);
  border-radius: 10px;
  overflow: hidden;
  background: var(--card);
  cursor: pointer;
}
.thumb.current {
  border: 2px solid var(--accent);
  box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.08);
}
.thumb img {
  width: 100%;
  height: 110px;
  object-fit: cover;
  display: block;
}
.thumb-label {
  position: absolute;
  left: 8px;
  bottom: 6px;
  background: rgba(0, 0, 0, 0.45);
  color: #fff;
  font-size: 12px;
  padding: 2px 6px;
  border-radius: 6px;
}
.thumb.active {
  outline: 2px solid var(--accent);
}
.preview-pair {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 12px;
}
.preview-box {
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 10px;
  background: var(--card);
}
.preview-title {
  color: var(--muted);
  font-size: 13px;
  margin-bottom: 6px;
}
.preview-content {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 10px;
  min-height: 260px;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}
.preview-content img {
  width: 100%;
  max-height: 480px;
  object-fit: contain;
}
.results-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.metrics-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(160px, 1fr));
  gap: 10px;
  margin-top: 12px;
}
.classification-result {
  background: linear-gradient(135deg, rgba(25, 118, 210, 0.1), rgba(25, 118, 210, 0.05));
  border: 2px solid rgba(25, 118, 210, 0.3);
  font-weight: 600;
}
.classification-conf {
  background: linear-gradient(135deg, rgba(76, 175, 80, 0.1), rgba(76, 175, 80, 0.05));
  border: 2px solid rgba(76, 175, 80, 0.3);
  font-weight: 600;
}
.param-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 10px;
}
.param-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.param-block.full {
  grid-column: 1 / -1;
}
.param-label {
  color: var(--muted);
  font-size: 13px;
}
.param-input {
  width: 100%;
  padding: 10px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: var(--card);
  color: var(--text);
}
/* 锈蚀深度分析区域 */
.rust-analysis-section {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--border);
}
.section-title {
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 12px;
  color: var(--text);
}
.score-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  margin-bottom: 12px;
}
.score-card {
  border-radius: 12px;
  padding: 16px;
  text-align: center;
  border: 2px solid var(--border);
}
.score-label {
  font-size: 13px;
  color: var(--muted);
  margin-bottom: 4px;
}
.score-value {
  font-size: 32px;
  font-weight: 700;
  line-height: 1.2;
}
.score-hint {
  font-size: 12px;
  margin-top: 4px;
}
.score-card.level-good {
  background: rgba(76, 175, 80, 0.08);
  border-color: rgba(76, 175, 80, 0.4);
}
.score-card.level-good .score-value { color: #4caf50; }
.score-card.level-good .score-hint { color: #4caf50; }
.score-card.level-warning {
  background: rgba(255, 152, 0, 0.08);
  border-color: rgba(255, 152, 0, 0.4);
}
.score-card.level-warning .score-value { color: #ff9800; }
.score-card.level-warning .score-hint { color: #ff9800; }
.score-card.level-danger {
  background: rgba(244, 67, 54, 0.08);
  border-color: rgba(244, 67, 54, 0.4);
}
.score-card.level-danger .score-value { color: #f44336; }
.score-card.level-danger .score-hint { color: #f44336; }
.type-corrosion {
  border-left: 3px solid #f44336;
}
.type-stain {
  border-left: 3px solid #ff9800;
}
.severity-light {
  border-left: 3px solid #4ade80;
}
.severity-moderate {
  border-left: 3px solid #facc15;
}
.severity-severe {
  border-left: 3px solid #ef4444;
}
.cost-box {
  font-weight: 500;
  background: linear-gradient(135deg, rgba(25, 118, 210, 0.06), rgba(25, 118, 210, 0.02));
  border: 1px solid rgba(25, 118, 210, 0.2);
}
@media (max-width: 960px) {
  .top-row {
    grid-template-columns: 1fr;
  }
  .metrics-row {
    grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  }
  .score-row {
    grid-template-columns: 1fr;
  }
}
</style>
