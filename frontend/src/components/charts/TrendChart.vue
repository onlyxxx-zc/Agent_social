<template>
  <div class="trend-chart">
    <div class="chart-legend">
      <span v-for="item in series" :key="item.key" class="legend-item">
        <span class="legend-dot" :style="{ background: item.color }"></span>
        {{ item.label }}
      </span>
      <span v-if="totalLabel" class="legend-total">{{ totalLabel }}</span>
    </div>

    <div ref="wrapRef" class="chart-canvas" :style="{ height: height + 'px' }">
      <svg
        class="chart-svg"
        :viewBox="`0 0 ${chartWidth} ${height}`"
        role="img"
        :aria-label="ariaLabel"
        tabindex="0"
        @pointermove="onPointerMove"
        @pointerleave="activeIndex = null"
        @blur="activeIndex = null"
        @keydown.left.prevent="step(-1)"
        @keydown.right.prevent="step(1)"
        @keydown.home.prevent="activeIndex = 0"
        @keydown.end.prevent="activeIndex = labels.length - 1"
      >
        <defs>
          <linearGradient :id="gradientId" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" :stop-color="primaryColor" stop-opacity="0.26" />
            <stop offset="100%" :stop-color="primaryColor" stop-opacity="0" />
          </linearGradient>
        </defs>

        <g>
          <template v-for="(tick, i) in yTicks" :key="'t' + i">
            <line
              :x1="PAD.l"
              :x2="chartWidth - PAD.r"
              :y1="tick.y"
              :y2="tick.y"
              stroke="var(--chart-grid)"
              stroke-width="1"
            />
            <text :x="PAD.l - 8" :y="tick.y + 3.5" text-anchor="end" class="axis-text">
              {{ formatCompact(tick.value) }}
            </text>
          </template>
        </g>

        <template v-for="(item, sIndex) in series" :key="item.key">
          <path
            v-if="sIndex === 0 && item.values.length > 1"
            :d="areaPath(item)"
            :fill="`url(#${gradientId})`"
            stroke="none"
            class="trend-area"
          />
          <path
            v-if="item.values.length > 1"
            :d="linePath(item)"
            :stroke="item.color"
            stroke-width="2.2"
            stroke-linecap="round"
            stroke-linejoin="round"
            fill="none"
            pathLength="1"
            class="trend-line"
            :style="{ '--line-delay': `${120 + sIndex * 160}ms` }"
          />
          <circle
            v-if="item.values.length === 1"
            :cx="xAt(0)"
            :cy="yAt(item.values[0])"
            r="3.5"
            :fill="item.color"
          />
        </template>

        <text
          v-for="(label, i) in xLabels"
          :key="'x' + i"
          :x="label.x"
          :y="height - 8"
          :text-anchor="label.anchor"
          class="axis-text"
        >
          {{ label.text }}
        </text>

        <g v-if="activeIndex !== null" pointer-events="none">
          <line
            :x1="xAt(activeIndex)"
            :x2="xAt(activeIndex)"
            :y1="PAD.t"
            :y2="height - PAD.b"
            stroke="var(--border-strong)"
            stroke-width="1"
            stroke-dasharray="3 3"
          />
          <circle
            v-for="item in series"
            :key="'halo' + item.key"
            :cx="xAt(activeIndex)"
            :cy="yAt(item.values[activeIndex])"
            r="9"
            :fill="item.color"
            opacity="0.16"
          />
          <circle
            v-for="item in series"
            :key="'d' + item.key"
            :cx="xAt(activeIndex)"
            :cy="yAt(item.values[activeIndex])"
            r="4"
            :fill="item.color"
            stroke="#fff"
            stroke-width="2"
          />
        </g>
      </svg>

      <div
        v-if="activeIndex !== null"
        class="chart-tooltip"
        :style="{ left: tooltipLeft }"
        role="status"
      >
        <div class="tooltip-title">{{ labels[activeIndex] }}</div>
        <div v-for="item in series" :key="item.key" class="tooltip-row">
          <span class="legend-dot" :style="{ background: item.color }"></span>
          <span class="tooltip-label">{{ item.label }}</span>
          <strong class="num">{{ formatter(item.values[activeIndex]) }}</strong>
        </div>
      </div>
    </div>

    <p class="sr-only">{{ ariaLabel }}</p>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { formatCompact } from '@/utils/format'

const props = defineProps({
  labels: { type: Array, default: () => [] },
  series: { type: Array, default: () => [] },
  height: { type: Number, default: 240 },
  totalLabel: { type: String, default: '' },
  formatter: { type: Function, default: (value) => Number(value || 0).toLocaleString('zh-CN') }
})

const PAD = { l: 44, r: 16, t: 14, b: 26 }
const activeIndex = ref(null)
const wrapRef = ref(null)
const chartWidth = ref(760)
const gradientId = `trend-${Math.random().toString(36).slice(2, 8)}`
let observer = null

const primaryColor = computed(() => props.series[0]?.color || '#d8382f')

const maxValue = computed(() => {
  const values = props.series.flatMap((item) => item.values.map((value) => Number(value) || 0))
  return niceCeil(Math.max(1, ...values))
})

const yTicks = computed(() => {
  const steps = 4
  return Array.from({ length: steps + 1 }, (_, index) => {
    const value = (maxValue.value / steps) * index
    return { value, y: yAt(value) }
  })
})

const xLabels = computed(() => {
  const count = props.labels.length
  if (!count) return []
  const target = Math.min(7, count)
  const stride = Math.max(1, Math.ceil(count / target))
  const items = []
  for (let index = 0; index < count; index += stride) {
    items.push({
      text: shortLabel(props.labels[index]),
      x: xAt(index),
      anchor: index === 0 ? 'start' : index >= count - stride ? 'end' : 'middle'
    })
  }
  return items
})

const ariaLabel = computed(() => {
  if (!props.labels.length) return '趋势图，暂无数据'
  const totals = props.series
    .map(
      (item) =>
        `${item.label}合计 ${props.formatter(item.values.reduce((sum, value) => sum + (Number(value) || 0), 0))}`
    )
    .join('，')
  return `趋势图，共 ${props.labels.length} 个数据点，${totals}。使用左右方向键查看具体数值。`
})

const tooltipLeft = computed(() => {
  if (activeIndex.value === null) return '0%'
  const ratio = xAt(activeIndex.value) / chartWidth.value
  return `clamp(70px, ${(ratio * 100).toFixed(2)}%, calc(100% - 70px))`
})

function niceCeil(value) {
  if (value <= 0) return 1
  const exponent = Math.pow(10, Math.floor(Math.log10(value)))
  const fraction = value / exponent
  const nice = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 2.5 ? 2.5 : fraction <= 5 ? 5 : 10
  return nice * exponent
}

function xAt(index) {
  const count = props.labels.length
  const innerW = chartWidth.value - PAD.l - PAD.r
  if (count <= 1) return PAD.l + innerW / 2
  return PAD.l + (index / (count - 1)) * innerW
}

function yAt(value) {
  const innerH = props.height - PAD.t - PAD.b
  const ratio = Math.min(1, Math.max(0, (Number(value) || 0) / maxValue.value))
  return PAD.t + innerH - ratio * innerH
}

function linePath(item) {
  return smoothPath(item.values.map((value, index) => [xAt(index), yAt(value)]))
}

function areaPath(item) {
  const last = item.values.length - 1
  return `${linePath(item)} L${xAt(last).toFixed(2)},${props.height - PAD.b} L${xAt(0).toFixed(2)},${props.height - PAD.b} Z`
}

/** Catmull-Rom → cubic Bézier smoothing; passes through every data point. */
function smoothPath(points) {
  if (points.length === 0) return ''
  if (points.length < 3) {
    return points
      .map(([x, y], index) => `${index === 0 ? 'M' : 'L'}${x.toFixed(2)},${y.toFixed(2)}`)
      .join(' ')
  }
  let path = `M${points[0][0].toFixed(2)},${points[0][1].toFixed(2)}`
  for (let i = 0; i < points.length - 1; i += 1) {
    const p0 = points[i - 1] || points[i]
    const p1 = points[i]
    const p2 = points[i + 1]
    const p3 = points[i + 2] || p2
    const c1x = p1[0] + (p2[0] - p0[0]) / 6
    const c1y = p1[1] + (p2[1] - p0[1]) / 6
    const c2x = p2[0] - (p3[0] - p1[0]) / 6
    const c2y = p2[1] - (p3[1] - p1[1]) / 6
    path += ` C${c1x.toFixed(2)},${c1y.toFixed(2)} ${c2x.toFixed(2)},${c2y.toFixed(2)} ${p2[0].toFixed(2)},${p2[1].toFixed(2)}`
  }
  return path
}

function shortLabel(label) {
  const text = String(label || '')
  const match = text.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (match) return `${Number(match[2])}/${Number(match[3])}`
  return text.length > 6 ? `${text.slice(0, 6)}…` : text
}

function onPointerMove(event) {
  const rect = event.currentTarget.getBoundingClientRect()
  if (!rect.width) return
  const x = ((event.clientX - rect.left) / rect.width) * chartWidth.value
  const count = props.labels.length
  if (!count) return
  const ratio = (x - PAD.l) / (chartWidth.value - PAD.l - PAD.r)
  const index = Math.round(ratio * (count - 1))
  activeIndex.value = Math.min(count - 1, Math.max(0, index))
}

function step(delta) {
  const count = props.labels.length
  if (!count) return
  const current = activeIndex.value ?? (delta > 0 ? -1 : count)
  activeIndex.value = Math.min(count - 1, Math.max(0, current + delta))
}

onMounted(() => {
  if (!wrapRef.value) return
  chartWidth.value = wrapRef.value.clientWidth || 760
  observer = new ResizeObserver((entries) => {
    const width = entries[0]?.contentRect.width
    if (width) chartWidth.value = width
  })
  observer.observe(wrapRef.value)
})

onBeforeUnmount(() => {
  observer?.disconnect()
})
</script>

<style scoped>
.trend-chart {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.chart-legend {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 14px;
  font-size: var(--text-xs);
  color: var(--ink-3);
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.legend-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex: none;
}

.legend-total {
  margin-left: auto;
  font-variant-numeric: tabular-nums;
  color: var(--ink-3);
}

.chart-canvas {
  position: relative;
  width: 100%;
}

.chart-svg {
  width: 100%;
  height: 100%;
  overflow: visible;
  touch-action: pan-y;
}

.chart-svg:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 4px;
  border-radius: 6px;
}

.trend-line {
  stroke-dasharray: 1;
  stroke-dashoffset: 1;
  animation: draw-line 1200ms var(--ease) var(--line-delay, 120ms) forwards;
  filter: drop-shadow(0 6px 10px rgba(17, 24, 39, 0.08));
}

.trend-area {
  animation: fade-in-soft 900ms var(--ease) 420ms both;
}

.axis-text {
  font-size: 11px;
  fill: var(--chart-axis);
  font-family: var(--font-sans);
  animation: fade-in-soft 700ms var(--ease) 300ms both;
}

.chart-tooltip {
  position: absolute;
  top: 2px;
  transform: translateX(-50%);
  min-width: 132px;
  padding: 8px 10px;
  border-radius: var(--r-sm);
  background: rgba(18, 20, 26, 0.94);
  color: #fff;
  box-shadow: var(--shadow-md);
  pointer-events: none;
  z-index: 2;
}

.tooltip-title {
  font-size: var(--text-2xs);
  color: rgba(255, 255, 255, 0.62);
  margin-bottom: 4px;
}

.tooltip-row {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
  line-height: 1.7;
}

.tooltip-label {
  color: rgba(255, 255, 255, 0.76);
}

.tooltip-row strong {
  margin-left: auto;
  font-variant-numeric: tabular-nums;
}
</style>
