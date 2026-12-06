<template>
  <div ref="wrapRef" class="scatter" :style="{ height: height + 'px' }">
    <svg
      class="scatter-svg"
      :viewBox="`0 0 ${chartWidth} ${height}`"
      role="img"
      :aria-label="ariaLabel"
      @pointerleave="activePoint = null"
    >
      <g>
        <template v-for="i in 5" :key="'g' + i">
          <line
            :x1="PAD.l"
            :x2="chartWidth - PAD.r"
            :y1="gridY(i)"
            :y2="gridY(i)"
            stroke="var(--chart-grid)"
            stroke-width="1"
          />
          <text :x="PAD.l - 8" :y="gridY(i) + 3.5" text-anchor="end" class="axis-text">
            {{ formatY(yMax - ((i - 1) / 4) * yMax) }}
          </text>
        </template>
        <text
          v-for="i in 5"
          :key="'x' + i"
          :x="gridX(i)"
          :y="height - 10"
          :text-anchor="i === 1 ? 'start' : i === 5 ? 'end' : 'middle'"
          class="axis-text"
        >
          {{ formatX(((i - 1) / 4) * xMax) }}
        </text>
      </g>

      <text :x="PAD.l" :y="12" class="axis-title">{{ yLabel }}</text>
      <text :x="chartWidth - PAD.r" :y="height - 10" text-anchor="end" class="axis-title">{{ xLabel }}</text>

      <circle
        v-for="(point, index) in points"
        :key="point.id"
        :cx="xFor(point.x)"
        :cy="yFor(point.y)"
        :r="radiusFor(point.size)"
        :fill="point.color"
        fill-opacity="0.18"
        :stroke="point.color"
        stroke-width="1.5"
        tabindex="0"
        class="bubble"
        :style="{ '--i': index }"
        :aria-label="`${point.label}，${xLabel} ${formatX(point.x)}，${yLabel} ${formatY(point.y)}`"
        @pointerenter="activePoint = point"
        @focus="activePoint = point"
        @blur="activePoint = null"
        @click="$emit('select', point)"
        @keydown.enter="$emit('select', point)"
      />
    </svg>

    <div
      v-if="activePoint"
      class="scatter-tooltip"
      :style="{ left: tooltipLeft, top: tooltipTop }"
    >
      <div class="scatter-title">{{ activePoint.label }}</div>
      <div class="scatter-row">
        <span>{{ xLabel }}</span>
        <strong class="num">{{ formatX(activePoint.x) }}</strong>
      </div>
      <div class="scatter-row">
        <span>{{ yLabel }}</span>
        <strong class="num">{{ formatY(activePoint.y) }}</strong>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { formatCompact } from '@/utils/format'

const props = defineProps({
  points: { type: Array, default: () => [] },
  height: { type: Number, default: 250 },
  xLabel: { type: String, default: '阅读 / 播放' },
  yLabel: { type: String, default: '互动率' },
  formatX: { type: Function, default: (value) => formatCompact(value) },
  formatY: { type: Function, default: (value) => `${(Number(value) || 0).toFixed(1)}%` }
})

defineEmits(['select'])

const PAD = { l: 46, r: 16, t: 22, b: 28 }
const wrapRef = ref(null)
const chartWidth = ref(720)
const activePoint = ref(null)
let observer = null

const xMax = computed(() => niceCeil(Math.max(1, ...props.points.map((point) => Number(point.x) || 0))))
const yMax = computed(() => niceCeil(Math.max(1, ...props.points.map((point) => Number(point.y) || 0))))
const maxSize = computed(() => Math.max(1, ...props.points.map((point) => Number(point.size) || 0)))

const ariaLabel = computed(() =>
  props.points.length
    ? `散点图，横轴${props.xLabel}，纵轴${props.yLabel}，共 ${props.points.length} 条内容`
    : '散点图，暂无数据'
)

const tooltipLeft = computed(() => {
  if (!activePoint.value) return '0%'
  return `clamp(80px, ${((xFor(activePoint.value.x) / chartWidth.value) * 100).toFixed(1)}%, calc(100% - 80px))`
})

const tooltipTop = computed(() => {
  if (!activePoint.value) return '0px'
  return `${Math.max(0, yFor(activePoint.value.y) - 78)}px`
})

function niceCeil(value) {
  const exponent = Math.pow(10, Math.floor(Math.log10(value)))
  const fraction = value / exponent
  const nice = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 2.5 ? 2.5 : fraction <= 5 ? 5 : 10
  return nice * exponent
}

function xFor(value) {
  const ratio = Math.min(1, Math.max(0, (Number(value) || 0) / xMax.value))
  return PAD.l + ratio * (chartWidth.value - PAD.l - PAD.r)
}

function yFor(value) {
  const ratio = Math.min(1, Math.max(0, (Number(value) || 0) / yMax.value))
  return props.height - PAD.b - ratio * (props.height - PAD.t - PAD.b)
}

function radiusFor(size) {
  const ratio = Math.sqrt((Number(size) || 0) / maxSize.value)
  return 4 + ratio * 9
}

function gridX(i) {
  return PAD.l + ((i - 1) / 4) * (chartWidth.value - PAD.l - PAD.r)
}

function gridY(i) {
  return PAD.t + ((i - 1) / 4) * (props.height - PAD.t - PAD.b)
}

onMounted(() => {
  if (!wrapRef.value) return
  chartWidth.value = wrapRef.value.clientWidth || 720
  observer = new ResizeObserver((entries) => {
    const width = entries[0]?.contentRect.width
    if (width) chartWidth.value = width
  })
  observer.observe(wrapRef.value)
})

onBeforeUnmount(() => observer?.disconnect())
</script>

<style scoped>
.scatter {
  position: relative;
  width: 100%;
}

.scatter-svg {
  width: 100%;
  height: 100%;
  overflow: visible;
}

.axis-text {
  font-size: 10.5px;
  fill: var(--chart-axis);
  font-family: var(--font-sans);
}

.axis-title {
  font-size: 10.5px;
  fill: var(--ink-4);
  font-family: var(--font-sans);
}

.bubble {
  cursor: pointer;
  transition: fill-opacity var(--dur) var(--ease);
  transform-box: fill-box;
  transform-origin: center;
  animation: pop-in 460ms var(--ease-spring) both;
  animation-delay: calc(var(--i, 0) * 40ms);
}

.bubble:hover,
.bubble:focus-visible {
  fill-opacity: 0.4;
  outline: none;
  stroke-width: 2.5;
}

.scatter-tooltip {
  position: absolute;
  transform: translateX(-50%);
  min-width: 150px;
  padding: 8px 10px;
  border-radius: var(--r-sm);
  background: rgba(18, 20, 26, 0.94);
  color: #fff;
  box-shadow: var(--shadow-md);
  pointer-events: none;
  z-index: 2;
}

.scatter-title {
  font-size: var(--text-xs);
  font-weight: 600;
  margin-bottom: 4px;
  max-width: 220px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.scatter-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: var(--text-2xs);
  color: rgba(255, 255, 255, 0.72);
  line-height: 1.7;
}

.scatter-row strong {
  color: #fff;
}
</style>
