<template>
  <div v-if="hasMulti" class="charts-container">
    <div class="chart-card">
      <h4>锈蚀面积占比分布（当前批次）</h4>
      <div class="chart-wrapper">
        <Pie ref="pieChartRef" v-if="items.length" :data="pieData" :options="pieOptions" />
        <div v-else class="no-data">暂无数据</div>
      </div>
    </div>
    <div class="chart-card">
      <h4>锈蚀面积 Top 10 文件</h4>
      <div class="chart-wrapper">
        <Bar ref="barChartRef" v-if="items.length" :data="barData" :options="barOptions" />
        <div v-else class="no-data">暂无数据</div>
      </div>
    </div>
    <div v-if="hasRustAnalysis" class="chart-card">
      <h4>锈蚀类型分布（锈蚀 vs 锈斑）</h4>
      <div class="chart-wrapper">
        <Pie ref="rustTypePieRef" :data="rustTypePieData" :options="pieOptions" />
      </div>
    </div>
    <div v-if="hasRustAnalysis" class="chart-card">
      <h4>严重程度分布（批次汇总）</h4>
      <div class="chart-wrapper">
        <Bar ref="severityBarRef" :data="severityBarData" :options="severityBarOptions" />
      </div>
    </div>
    <div v-if="hasRustAnalysis" class="chart-card">
      <h4>安全评分 Top 10（最低分优先）</h4>
      <div class="chart-wrapper">
        <Bar ref="safetyBarRef" :data="safetyBarData" :options="scoreBarOptions" />
      </div>
    </div>
    <div v-if="hasRustAnalysis" class="chart-card">
      <h4>美观评分 Top 10（最低分优先）</h4>
      <div class="chart-wrapper">
        <Bar ref="aestheticBarRef" :data="aestheticBarData" :options="scoreBarOptions" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  Chart as ChartJS,
  Title,
  Tooltip,
  Legend,
  BarElement,
  CategoryScale,
  LinearScale,
  ArcElement
} from 'chart.js'
import type { ChartOptions } from 'chart.js'
import { Bar, Pie } from 'vue-chartjs'

type RustAnalysis = {
  corrosion_count: number
  stain_count: number
  safety_score: number
  aesthetic_score: number
  severity_distribution: { light: number; moderate: number; severe: number }
}

type ChartItem = { filename: string; metrics?: { area_ratio?: number; rust_analysis?: RustAnalysis } }

const props = defineProps<{ items: ChartItem[] }>()

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend, ArcElement)

const pieChartRef = ref<any>(null)
const barChartRef = ref<any>(null)
const rustTypePieRef = ref<any>(null)
const severityBarRef = ref<any>(null)
const safetyBarRef = ref<any>(null)
const aestheticBarRef = ref<any>(null)

const items = computed(() => props.items || [])
const hasMulti = computed(() => items.value.length > 1)
const hasRustAnalysis = computed(() => items.value.some(i => i.metrics?.rust_analysis))

defineExpose({
  getChartImages: () => {
    return {
      pie: pieChartRef.value?.chart?.toBase64Image(),
      bar: barChartRef.value?.chart?.toBase64Image(),
      rustTypePie: rustTypePieRef.value?.chart?.toBase64Image(),
      severityBar: severityBarRef.value?.chart?.toBase64Image(),
      safetyBar: safetyBarRef.value?.chart?.toBase64Image(),
      aestheticBar: aestheticBarRef.value?.chart?.toBase64Image()
    }
  }
})

// 1. 饼图数据：锈蚀严重程度分布
const pieData = computed(() => {
  let low = 0, mid = 0, high = 0
  items.value.forEach(item => {
    const ratio = item.metrics?.area_ratio || 0
    if (ratio < 0.001) low++
    else if (ratio < 0.01) mid++
    else high++
  })

  return {
    labels: ['轻微 (<0.1%)', '中度 (0.1%-1%)', '严重 (>1%)'],
    datasets: [
      {
        backgroundColor: ['#4ade80', '#facc15', '#ef4444'],
        data: [low, mid, high]
      }
    ]
  }
})

const pieOptions = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: {
      position: 'bottom' as const
    }
  }
}

// 2. 柱状图数据：重点关注目标排行
const barData = computed(() => {
  // 按面积比例降序排序，取前10
  const sorted = [...items.value]
    .sort((a, b) => (b.metrics?.area_ratio || 0) - (a.metrics?.area_ratio || 0))
    .slice(0, 10)

  return {
    labels: sorted.map(item => item.filename.length > 14 ? item.filename.slice(0, 14) + '...' : item.filename),
    datasets: [
      {
        label: '面积比例（0-1）',
        backgroundColor: '#3b82f6',
        data: sorted.map(item => item.metrics?.area_ratio || 0)
      }
    ]
  }
})

const barOptions: ChartOptions<'bar'> = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: {
      display: true,
      position: 'bottom'
    }
  },
  scales: {
    y: {
      beginAtZero: true,
      title: {
        display: true,
        text: '面积比例 (0-1)'
      }
    },
    x: {
      title: {
        display: true,
        text: '文件（按面积比例降序）'
      }
    }
  }
}

// 3. 锈蚀类型饼图：corrosion vs stain
const rustTypePieData = computed(() => {
  let corrosionTotal = 0
  let stainTotal = 0
  items.value.forEach(item => {
    const ra = item.metrics?.rust_analysis
    if (ra) {
      corrosionTotal += ra.corrosion_count
      stainTotal += ra.stain_count
    }
  })
  return {
    labels: ['锈蚀（影响安全）', '锈斑（影响美观）'],
    datasets: [{
      backgroundColor: ['#ef4444', '#ff9800'],
      data: [corrosionTotal, stainTotal]
    }]
  }
})

// 4. 严重程度汇总柱状图
const severityBarData = computed(() => {
  let light = 0, moderate = 0, severe = 0
  items.value.forEach(item => {
    const sd = item.metrics?.rust_analysis?.severity_distribution
    if (sd) {
      light += sd.light
      moderate += sd.moderate
      severe += sd.severe
    }
  })
  return {
    labels: ['轻度', '中度', '重度'],
    datasets: [{
      label: '区域数量',
      backgroundColor: ['#4ade80', '#facc15', '#ef4444'],
      data: [light, moderate, severe]
    }]
  }
})

const severityBarOptions: ChartOptions<'bar'> = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: { legend: { display: false } },
  scales: {
    y: { beginAtZero: true, title: { display: true, text: '区域数量' } },
    x: { title: { display: true, text: '严重程度' } }
  }
}

// 5. 安全评分排行（最低分优先）
const safetyBarData = computed(() => {
  const withScore = items.value
    .filter(i => i.metrics?.rust_analysis)
    .sort((a, b) => (a.metrics!.rust_analysis!.safety_score) - (b.metrics!.rust_analysis!.safety_score))
    .slice(0, 10)
  return {
    labels: withScore.map(i => i.filename.length > 14 ? i.filename.slice(0, 14) + '...' : i.filename),
    datasets: [{
      label: '安全评分',
      backgroundColor: withScore.map(i => {
        const s = i.metrics!.rust_analysis!.safety_score
        return s >= 80 ? '#4caf50' : s >= 60 ? '#ff9800' : '#f44336'
      }),
      data: withScore.map(i => i.metrics!.rust_analysis!.safety_score)
    }]
  }
})

// 6. 美观评分排行（最低分优先）
const aestheticBarData = computed(() => {
  const withScore = items.value
    .filter(i => i.metrics?.rust_analysis)
    .sort((a, b) => (a.metrics!.rust_analysis!.aesthetic_score) - (b.metrics!.rust_analysis!.aesthetic_score))
    .slice(0, 10)
  return {
    labels: withScore.map(i => i.filename.length > 14 ? i.filename.slice(0, 14) + '...' : i.filename),
    datasets: [{
      label: '美观评分',
      backgroundColor: withScore.map(i => {
        const s = i.metrics!.rust_analysis!.aesthetic_score
        return s >= 80 ? '#4caf50' : s >= 60 ? '#ff9800' : '#f44336'
      }),
      data: withScore.map(i => i.metrics!.rust_analysis!.aesthetic_score)
    }]
  }
})

const scoreBarOptions: ChartOptions<'bar'> = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: { legend: { display: false } },
  scales: {
    y: { beginAtZero: true, max: 100, title: { display: true, text: '评分 (0-100)' } },
    x: { title: { display: true, text: '文件（按评分升序）' } }
  }
}
</script>

<style scoped>
.charts-container {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1rem;
  margin-top: 1rem;
}

.chart-card {
  background: var(--card);
  padding: 1rem;
  border-radius: 8px;
  border: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  height: 350px;
}

.chart-card h4 {
  margin: 0 0 1rem 0;
  font-size: 1rem;
  color: var(--text-main);
  text-align: center;
}

.chart-wrapper {
  flex: 1;
  position: relative;
  min-height: 0; /* Fix for flex child overflow */
}

.no-data {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: var(--text-muted);
  font-size: 0.9rem;
}

@media (max-width: 768px) {
  .charts-container {
    grid-template-columns: 1fr;
  }
}
</style>
