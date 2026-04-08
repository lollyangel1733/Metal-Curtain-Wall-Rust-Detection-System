import { jsPDF } from 'jspdf'

interface ReportItem {
  filename: string
  input: string
  output: string
  params: any
  metrics: any
  batchId?: string
  batchOrder?: number
}

const REPORT_SEQ_KEY = 'corrosion-report-seq'

function nextReportSeq(): number {
  try {
    const raw = localStorage.getItem(REPORT_SEQ_KEY)
    const current = raw ? parseInt(raw, 10) || 0 : 0
    const next = current + 1
    localStorage.setItem(REPORT_SEQ_KEY, String(next))
    return next
  } catch {
    // 若 localStorage 不可用则退化为时间戳，但仍返回数字便于编号
    return Math.floor(Date.now() / 1000)
  }
}

function padSeq(seq: number, width = 4): string {
  return seq.toString().padStart(width, '0')
}

async function ensureCJKFont(pdf: jsPDF): Promise<boolean> {
  // 若已加载则直接返回
  if ((pdf as any)._cjkLoaded) return true

  const cacheKey = 'corrosion-font-noto-sc'
  const sources = [
    '/fonts/NotoSansSC-Regular.ttf',
    'https://unpkg.com/@fontsource/noto-sans-sc/files/noto-sans-sc-chinese-simplified-400-normal.ttf'
  ]

  // 先尝试从 sessionStorage 拿缓存的 base64，避免重复 fetch
  const cached = typeof sessionStorage !== 'undefined' ? sessionStorage.getItem(cacheKey) : null
  if (cached) {
    try {
      pdf.addFileToVFS('NotoSansSC-Regular.ttf', cached)
      pdf.addFont('NotoSansSC-Regular.ttf', 'NotoSansSC', 'normal')
      pdf.setFont('NotoSansSC', 'normal')
      ;(pdf as any)._cjkLoaded = true
      return true
    } catch (e) {
      console.warn('Cached font load failed, will refetch', e)
    }
  }

  for (const src of sources) {
    try {
      const res = await fetch(src)
      if (!res.ok) throw new Error(`font fetch failed: ${res.status}`)
      const buf = await res.arrayBuffer()
      const base64 = bufferToBase64(buf)
      pdf.addFileToVFS('NotoSansSC-Regular.ttf', base64)
      pdf.addFont('NotoSansSC-Regular.ttf', 'NotoSansSC', 'normal')
      pdf.setFont('NotoSansSC', 'normal')
      ;(pdf as any)._cjkLoaded = true
      if (typeof sessionStorage !== 'undefined') {
        sessionStorage.setItem(cacheKey, base64)
      }
      return true
    } catch (e) {
      console.warn('CJK font fetch failed', src, e)
      continue
    }
  }

  console.warn('CJK font unavailable, fallback to Helvetica')
  return false
}

function bufferToBase64(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf)
  let binary = ''
  for (let i = 0; i < bytes.length; i++) {
    binary += String.fromCharCode(bytes[i])
  }
  return btoa(binary)
}

export async function generatePDFReport(items: ReportItem[], chartImages?: { pie?: string, bar?: string }) {
  if (!items.length) return

  const reportSeq = nextReportSeq()
  const today = new Date()
  const year = today.getFullYear()
  const m = String(today.getMonth() + 1).padStart(2, '0')
  const d = String(today.getDate()).padStart(2, '0')
  const reportId = `R${year}${m}${d}${padSeq(reportSeq)}`

  const pdf = new jsPDF('p', 'mm', 'a4')
  const hasCJK = await ensureCJKFont(pdf)
  if (!hasCJK) pdf.setFont('helvetica', 'normal')
  const pageWidth = pdf.internal.pageSize.getWidth()
  const pageHeight = pdf.internal.pageSize.getHeight()
  const margin = 10
  const contentWidth = pageWidth - margin * 2

  let y = margin

  // 标题与报告编号
  pdf.setFontSize(18)
  pdf.text('Corrosion Detection Report', pageWidth / 2, y, { align: 'center' })
  y += 12

  pdf.setFontSize(12)
  pdf.text(`Report ID: ${reportId}`, margin, y)
  y += 8

  // 日期与摘要
  pdf.setFontSize(10)
  pdf.text(`Date: ${new Date().toLocaleString()}`, margin, y)
  y += 8
  pdf.text(`Total Images: ${items.length}`, margin, y)
  y += 12

  // 图表（如果提供）
  if (chartImages) {
    const chartHeight = 70
    const chartWidth = (contentWidth / 2) - 5
    
    try {
      if (chartImages.pie) {
        pdf.addImage(chartImages.pie, 'PNG', margin, y, chartWidth, chartHeight)
      }
      if (chartImages.bar) {
        pdf.addImage(chartImages.bar, 'PNG', margin + chartWidth + 10, y, chartWidth, chartHeight)
      }
      if (chartImages.pie || chartImages.bar) {
        y += chartHeight + 10
      }
    } catch (e) {
      console.error('Error adding charts to PDF', e)
    }
  }

  // 按 batch 分组，保持首次出现的顺序
  type BatchGroup = { id: string; items: ReportItem[]; orderHint: number }
  const batchList: BatchGroup[] = []
  const map = new Map<string, BatchGroup>()
  for (const item of items) {
    const bid = item.batchId || 'N/A'
    let group = map.get(bid)
    if (!group) {
      group = { id: bid, items: [], orderHint: Number.POSITIVE_INFINITY }
      map.set(bid, group)
      batchList.push(group)
    }
    group.items.push(item)
    if (typeof item.batchOrder === 'number') {
      group.orderHint = Math.min(group.orderHint, item.batchOrder)
    }
  }

  for (let b = 0; b < batchList.length; b++) {
    const bid = batchList[b].id
    const list = batchList[b].items
    const labelNumber = isFinite(batchList[b].orderHint) ? (batchList[b].orderHint as number) : b + 1

    // 批次标题
    pdf.setFontSize(13)
    if (!hasCJK) pdf.setFont('helvetica', 'bold')
    else pdf.setFont('NotoSansSC', 'normal')
    const batchLabel = bid !== 'N/A' ? bid : `Batch-${padSeq(labelNumber, 2)}`
    const batchTitle = hasCJK
      ? `批次 #${padSeq(labelNumber, 2)} (${batchLabel})`
      : `Batch #${padSeq(labelNumber, 2)} (${batchLabel})`
    pdf.text(batchTitle, margin, y)
    if (!hasCJK) pdf.setFont('helvetica', 'normal')
    else pdf.setFont('NotoSansSC', 'normal')
    y += 8

    for (let i = 0; i < list.length; i++) {
      const item = list[i]

      // 检查是否需要新页面
      if (y > pageHeight - 100) {
        pdf.addPage()
        y = margin
      }

      const safeBatch = batchLabel.replace(/\s+/g, '_')
      const itemSeqLabel = `${reportId}-B${padSeq(labelNumber, 2)}-${padSeq(i + 1, 2)}-${safeBatch}`

      // 编号
      pdf.setFontSize(12)
      if (!hasCJK) pdf.setFont('helvetica', 'bold')
      else pdf.setFont('NotoSansSC', 'normal')
      pdf.text(`ID: ${itemSeqLabel}`, margin, y)
      if (!hasCJK) pdf.setFont('helvetica', 'normal')
      else pdf.setFont('NotoSansSC', 'normal')
      y += 6

      // 文件名
      pdf.setFontSize(9)
      pdf.text(`File: ${item.filename}`, margin, y)
      y += 8

      // 图像
      const imgHeight = 60
      const imgWidth = (contentWidth / 2) - 2
      
      try {
        const inputData = await getImageData(item.input)
        if (inputData) {
          pdf.addImage(inputData, 'JPEG', margin, y, imgWidth, imgHeight, undefined, 'FAST')
          pdf.setFontSize(10)
          if (!hasCJK) pdf.setFont('helvetica', 'bold')
          else pdf.setFont('NotoSansSC', 'normal')
          pdf.text('Before', margin, y + imgHeight + 6)
          if (!hasCJK) pdf.setFont('helvetica', 'normal')
          else pdf.setFont('NotoSansSC', 'normal')
        }

        const outputData = await getImageData(item.output)
        if (outputData) {
          pdf.addImage(outputData, 'JPEG', margin + imgWidth + 4, y, imgWidth, imgHeight, undefined, 'FAST')
          pdf.setFontSize(10)
          if (!hasCJK) pdf.setFont('helvetica', 'bold')
          else pdf.setFont('NotoSansSC', 'normal')
          pdf.text('After', margin + imgWidth + 4, y + imgHeight + 6)
          if (!hasCJK) pdf.setFont('helvetica', 'normal')
          else pdf.setFont('NotoSansSC', 'normal')
        }
      } catch (e) {
        console.error('Error adding image to PDF', e)
      }

      y += imgHeight + 10

      // 信息块（表格形式突出关键数据）
      const areaRatio = item.metrics?.area_ratio ?? 0
      const countVal = item.metrics?.count ?? 0
      const avgConf = item.metrics?.avg_conf ?? 0
      const classification = item.metrics?.classification
      const confThresh = item.params.conf
      const iouThresh = item.params.iou
      const modelName = item.params.model || 'N/A'

      const tableX = margin
      const tableWidth = contentWidth
      const colWidth = tableWidth / 3
      const baseRow = 8
      const lineHeight = 4.5
      const pad = 4

      const measureHeight = (lines: string[]) => Math.max(baseRow, lines.length * lineHeight + pad)

      const metricValuesRaw = [
        String(countVal),
        `${(areaRatio * 100).toFixed(2)}%`,
        avgConf ? avgConf.toFixed(2) : '0'
      ]
      const metricLines = metricValuesRaw.map((val) => pdf.splitTextToSize(val, colWidth - 4))
      const metricRowHeight = measureHeight(metricLines.flat())

      const modelLines = pdf.splitTextToSize(modelName, colWidth - 4)
      const paramsValuesRaw: (string | string[])[] = [modelLines, confThresh?.toString() ?? 'N/A', iouThresh?.toString() ?? 'N/A']
      const paramsLines = paramsValuesRaw.map((val) => (Array.isArray(val) ? val : [val]))
      const paramsRowHeight = measureHeight(paramsLines.flat())

      const headerHeight = baseRow
      const neededHeight = headerHeight + metricRowHeight + paramsRowHeight + 10
      if (y > pageHeight - neededHeight) {
        pdf.addPage()
        y = margin
      }

      pdf.setDrawColor(180)
      pdf.setLineWidth(0.1)
      pdf.setFontSize(9)

      // Metrics 表头
      const header = [hasCJK ? '数量' : 'Count', hasCJK ? '面积占比' : 'Area %', hasCJK ? '平均置信度' : 'Avg Conf']
      for (let c = 0; c < 3; c++) {
        const x = tableX + c * colWidth
        pdf.rect(x, y, colWidth, headerHeight)
        if (!hasCJK) pdf.setFont('helvetica', 'bold')
        else pdf.setFont('NotoSansSC', 'normal')
        pdf.text(header[c], x + 2, y + 5)
      }
      if (!hasCJK) pdf.setFont('helvetica', 'normal')
      else pdf.setFont('NotoSansSC', 'normal')

      // Metrics 数值行（自适应行高）
      const metricY = y + headerHeight
      for (let c = 0; c < 3; c++) {
        const x = tableX + c * colWidth
        pdf.rect(x, metricY, colWidth, metricRowHeight)
        pdf.text(metricLines[c], x + 2, metricY + 5)
      }

      // Params 行：Model / Conf / IOU（自适应行高）
      const paramsY = metricY + metricRowHeight
      const paramsHeader = [hasCJK ? '模型' : 'Model', 'Conf', 'IOU']
      for (let c = 0; c < 3; c++) {
        const x = tableX + c * colWidth
        pdf.rect(x, paramsY, colWidth, paramsRowHeight)
        if (!hasCJK) pdf.setFont('helvetica', 'bold')
        else pdf.setFont('NotoSansSC', 'normal')
        pdf.text(paramsHeader[c], x + 2, paramsY + 5)
        if (!hasCJK) pdf.setFont('helvetica', 'normal')
        else pdf.setFont('NotoSansSC', 'normal')
        pdf.text(paramsLines[c], x + 2, paramsY + 10)
      }

      // 如果有分类结果，添加分类信息行（放在最下面，带颜色）
      let finalY = paramsY + paramsRowHeight
      if (classification && classification.label) {
        const classHeader = hasCJK ? '分类' : 'Classification'
        const classLabel = classification.label
        const classConf = `${(classification.confidence * 100).toFixed(1)}%`
        const classRowHeight = baseRow
        
        // 第一列：浅蓝色背景，深蓝色文字
        pdf.setFillColor(173, 216, 230) // 浅蓝色背景
        pdf.setDrawColor(180)
        pdf.rect(tableX, finalY, colWidth, classRowHeight, 'FD')
        pdf.setTextColor(0, 51, 102) // 深蓝色文字
        if (!hasCJK) pdf.setFont('helvetica', 'bold')
        else pdf.setFont('NotoSansSC', 'normal')
        pdf.text(classHeader, tableX + 2, finalY + 5)
        if (!hasCJK) pdf.setFont('helvetica', 'normal')
        else pdf.setFont('NotoSansSC', 'normal')
        
        // 第二列：深蓝色背景，浅蓝色文字
        pdf.setFillColor(0, 51, 102) // 深蓝色背景
        pdf.rect(tableX + colWidth, finalY, colWidth, classRowHeight, 'FD')
        pdf.setTextColor(173, 216, 230) // 浅蓝色文字
        pdf.text(classLabel, tableX + colWidth + 2, finalY + 5)
        
        // 第三列：深蓝色背景，浅蓝色文字
        pdf.setFillColor(0, 51, 102) // 深蓝色背景
        pdf.rect(tableX + colWidth * 2, finalY, colWidth, classRowHeight, 'FD')
        pdf.setTextColor(173, 216, 230) // 浅蓝色文字
        pdf.text(classConf, tableX + colWidth * 2 + 2, finalY + 5)
        
        // 恢复默认文字颜色
        pdf.setTextColor(0, 0, 0) // 黑色
        
        finalY += classRowHeight
      }

      // 工程评估区块（rust_analysis）
      const rustAnalysis = item.metrics?.rust_analysis
      if (rustAnalysis) {
        // 检查是否需要换页
        if (finalY > pageHeight - 60) {
          pdf.addPage()
          finalY = margin
        }

        finalY += 4
        pdf.setDrawColor(180)
        pdf.setFontSize(10)
        if (!hasCJK) pdf.setFont('helvetica', 'bold')
        else pdf.setFont('NotoSansSC', 'normal')
        const engTitle = hasCJK ? '工程评估' : 'Engineering Assessment'
        pdf.text(engTitle, tableX, finalY + 5)
        if (!hasCJK) pdf.setFont('helvetica', 'normal')
        else pdf.setFont('NotoSansSC', 'normal')
        finalY += 8

        pdf.setFontSize(9)

        // 安全评分 & 美观评分行
        const halfCol = tableWidth / 2
        const scoreRowH = baseRow
        const safetyLabel = hasCJK ? '安全评分' : 'Safety Score'
        const aestheticLabel = hasCJK ? '美观评分' : 'Aesthetic Score'

        // 安全评分 - 颜色编码
        const safetyScore = rustAnalysis.safety_score
        if (safetyScore >= 80) pdf.setFillColor(200, 240, 200)
        else if (safetyScore >= 60) pdf.setFillColor(255, 240, 200)
        else pdf.setFillColor(255, 210, 210)
        pdf.rect(tableX, finalY, halfCol, scoreRowH, 'FD')
        pdf.setTextColor(0, 0, 0)
        pdf.text(`${safetyLabel}: ${safetyScore}`, tableX + 2, finalY + 5)

        // 美观评分 - 颜色编码
        const aestheticScore = rustAnalysis.aesthetic_score
        if (aestheticScore >= 80) pdf.setFillColor(200, 240, 200)
        else if (aestheticScore >= 60) pdf.setFillColor(255, 240, 200)
        else pdf.setFillColor(255, 210, 210)
        pdf.rect(tableX + halfCol, finalY, halfCol, scoreRowH, 'FD')
        pdf.text(`${aestheticLabel}: ${aestheticScore}`, tableX + halfCol + 2, finalY + 5)
        pdf.setTextColor(0, 0, 0)
        finalY += scoreRowH

        // 锈蚀类型 & 严重程度行
        const typeRowH = baseRow
        const corrosionLabel = hasCJK
          ? `锈蚀: ${rustAnalysis.corrosion_count}处 (${(rustAnalysis.corrosion_area_ratio * 100).toFixed(2)}%)`
          : `Corrosion: ${rustAnalysis.corrosion_count} (${(rustAnalysis.corrosion_area_ratio * 100).toFixed(2)}%)`
        const stainLabel = hasCJK
          ? `锈斑: ${rustAnalysis.stain_count}处 (${(rustAnalysis.stain_area_ratio * 100).toFixed(2)}%)`
          : `Stain: ${rustAnalysis.stain_count} (${(rustAnalysis.stain_area_ratio * 100).toFixed(2)}%)`

        pdf.setFillColor(255, 245, 245)
        pdf.rect(tableX, finalY, halfCol, typeRowH, 'FD')
        pdf.text(corrosionLabel, tableX + 2, finalY + 5)

        pdf.setFillColor(255, 250, 240)
        pdf.rect(tableX + halfCol, finalY, halfCol, typeRowH, 'FD')
        pdf.text(stainLabel, tableX + halfCol + 2, finalY + 5)
        finalY += typeRowH

        // 严重程度分布行
        const sevDist = rustAnalysis.severity_distribution
        const thirdCol = tableWidth / 3
        const sevRowH = baseRow
        const lightLabel = hasCJK ? `轻度: ${sevDist.light}` : `Light: ${sevDist.light}`
        const modLabel = hasCJK ? `中度: ${sevDist.moderate}` : `Moderate: ${sevDist.moderate}`
        const sevLabel = hasCJK ? `重度: ${sevDist.severe}` : `Severe: ${sevDist.severe}`

        pdf.setFillColor(220, 255, 220)
        pdf.rect(tableX, finalY, thirdCol, sevRowH, 'FD')
        pdf.text(lightLabel, tableX + 2, finalY + 5)

        pdf.setFillColor(255, 255, 200)
        pdf.rect(tableX + thirdCol, finalY, thirdCol, sevRowH, 'FD')
        pdf.text(modLabel, tableX + thirdCol + 2, finalY + 5)

        pdf.setFillColor(255, 220, 220)
        pdf.rect(tableX + thirdCol * 2, finalY, thirdCol, sevRowH, 'FD')
        pdf.text(sevLabel, tableX + thirdCol * 2 + 2, finalY + 5)
        finalY += sevRowH

        // 维修成本 & 工期行
        const costInfo = rustAnalysis.estimated_repair_cost_per_m2
        const daysInfo = rustAnalysis.estimated_repair_days
        if (costInfo && costInfo.max > 0) {
          const costRowH = baseRow
          const costLabel = hasCJK
            ? `维修成本: ${costInfo.min}~${costInfo.max} ${costInfo.unit}/m²`
            : `Cost: ${costInfo.min}~${costInfo.max} ${costInfo.unit}/m²`
          const daysLabel = hasCJK
            ? `维修工期: ${daysInfo.min}~${daysInfo.max} 天`
            : `Duration: ${daysInfo.min}~${daysInfo.max} days`

          pdf.setFillColor(230, 240, 255)
          pdf.rect(tableX, finalY, halfCol, costRowH, 'FD')
          pdf.text(costLabel, tableX + 2, finalY + 5)

          pdf.rect(tableX + halfCol, finalY, halfCol, costRowH, 'FD')
          pdf.text(daysLabel, tableX + halfCol + 2, finalY + 5)
          finalY += costRowH
        }
      }

      y = finalY + 12 // 下一项的间距
    }

    y += 4 // 批次之间留白
  }

  pdf.save(`corrosion_report_${reportId}.pdf`)
}

async function getImageData(url: string): Promise<string | null> {
  if (!url) return null
  
  // 如果已经是 base64 data URI，直接返回
  if (url.startsWith('data:image')) return url

  try {
    let fetchUrl = url
    
    // 如果是后端服务器路径（/images/...），通过 Nuxt API 代理访问避免 CORS
    if (url.startsWith('/images/') || url.startsWith('images/')) {
      // 使用相对路径，会自动使用当前域名（localhost:3000）
      // Nuxt 会将请求代理到后端
      fetchUrl = `/api/proxy-image?path=${encodeURIComponent(url)}`
    } 
    // 如果是绝对路径（http://127.0.0.1:8000/images/...），也通过代理
    else if (url.includes('/images/') && (url.startsWith('http://127.0.0.1') || url.startsWith('http://localhost'))) {
      const pathMatch = url.match(/\/images\/.+/)
      if (pathMatch) {
        fetchUrl = `/api/proxy-image?path=${encodeURIComponent(pathMatch[0])}`
      }
    }
    // blob: URL 和其他 http(s): URL 直接访问
    
    const res = await fetch(fetchUrl)
    if (!res.ok) {
      console.error(`Failed to fetch image: ${res.status} ${res.statusText}`, fetchUrl)
      return null
    }
    
    const blob = await res.blob()
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onloadend = () => resolve(reader.result as string)
      reader.onerror = () => {
        console.error('FileReader error', fetchUrl)
        reject(null)
      }
      reader.readAsDataURL(blob)
    })
  } catch (e) {
    console.error('Failed to load image', url, e)
    return null
  }
}
