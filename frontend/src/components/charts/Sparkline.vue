<template>
  <svg
    class="sparkline"
    :width="width"
    :height="height"
    :viewBox="`0 0 ${width} ${height}`"
    fill="none"
    aria-hidden="true"
    focusable="false"
  >
    <path v-if="areaPath" :d="areaPath" :fill="color" opacity="0.12" class="spark-area" />
    <path
      v-if="linePath"
      :d="linePath"
      :stroke="color"
      stroke-width="1.7"
      stroke-linecap="round"
      stroke-linejoin="round"
      fill="none"
      pathLength="1"
      class="spark-line"
    />
    <circle v-if="lastPoint" :cx="lastPoint[0]" :cy="lastPoint[1]" r="2.4" :fill="color" class="spark-dot" />
  </svg>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  values: { type: Array, default: () => [] },
  width: { type: Number, default: 76 },
  height: { type: Number, default: 26 },
  color: { type: String, default: '#d8382f' }
})

const points = computed(() => {
  const values = props.values.map((value) => Number(value) || 0)
  if (!values.length) return []
  const max = Math.max(...values)
  const min = Math.min(...values)
  const span = max - min || 1
  const pad = 2
  const innerW = props.width - pad * 2
  const innerH = props.height - pad * 2
  return values.map((value, index) => {
    const x = values.length === 1 ? props.width / 2 : pad + (index / (values.length - 1)) * innerW
    const y = pad + innerH - ((value - min) / span) * innerH
    return [x, y]
  })
})

const linePath = computed(() => smoothPath(points.value))

function smoothPath(points) {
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

const areaPath = computed(() => {
  if (points.value.length < 2) return ''
  const [firstX] = points.value[0]
  const [lastX] = points.value[points.value.length - 1]
  return `${linePath.value} L${lastX.toFixed(2)},${props.height} L${firstX.toFixed(2)},${props.height} Z`
})

const lastPoint = computed(() => points.value[points.value.length - 1] || null)
</script>

<style scoped>
.sparkline {
  display: block;
  overflow: visible;
}

.spark-line {
  stroke-dasharray: 1;
  stroke-dashoffset: 1;
  animation: draw-line 900ms var(--ease) 120ms forwards;
}

.spark-area {
  animation: fade-in-soft 700ms var(--ease) 260ms both;
}

.spark-dot {
  animation: pop-in 400ms var(--ease-spring) 800ms both;
  transform-box: fill-box;
  transform-origin: center;
}
</style>
