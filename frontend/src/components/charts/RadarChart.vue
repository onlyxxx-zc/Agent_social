<template>
  <svg
    :viewBox="`0 0 ${size} ${size}`"
    class="radar"
    role="img"
    :aria-label="ariaLabel"
  >
    <g>
      <polygon
        v-for="ring in rings"
        :key="ring"
        :points="ring"
        fill="none"
        stroke="var(--chart-grid)"
        stroke-width="1"
      />
      <line
        v-for="(axis, index) in axes"
        :key="'axis' + index"
        :x1="center"
        :y1="center"
        :x2="pointFor(index, 1).x"
        :y2="pointFor(index, 1).y"
        stroke="var(--chart-grid)"
        stroke-width="1"
      />

      <polygon
        v-if="hasCompare"
        :points="polygonFor('compareValue')"
        fill="rgba(27, 95, 193, 0.08)"
        stroke="var(--chart-2)"
        stroke-width="1.5"
        stroke-dasharray="4 3"
        class="radar-compare"
      />
      <polygon
        :points="polygonFor('value')"
        fill="rgba(216, 56, 47, 0.14)"
        stroke="var(--chart-1)"
        stroke-width="2"
        class="radar-area"
      />

      <template v-for="(axis, index) in axes" :key="'pt' + index">
        <circle
          :cx="pointFor(index, ratio(axis.value)).x"
          :cy="pointFor(index, ratio(axis.value)).y"
          r="3"
          fill="var(--chart-1)"
          stroke="#fff"
          stroke-width="1.5"
        />
        <text
          :x="labelPoint(index).x"
          :y="labelPoint(index).y"
          :text-anchor="labelPoint(index).anchor"
          class="radar-label"
        >
          {{ axis.label }}
        </text>
        <text
          :x="labelPoint(index).x"
          :y="labelPoint(index).y + 13"
          :text-anchor="labelPoint(index).anchor"
          class="radar-value"
        >
          {{ axis.value === null ? '—' : axis.value }}
        </text>
      </template>
    </g>
  </svg>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  axes: { type: Array, default: () => [] },
  size: { type: Number, default: 260 },
  max: { type: Number, default: 100 }
})

const center = computed(() => props.size / 2)
const radius = computed(() => props.size / 2 - 44)
const rings = computed(() => {
  const levels = [0.25, 0.5, 0.75, 1]
  return levels.map((level) =>
    props.axes.map((_, index) => {
      const point = pointFor(index, level)
      return `${point.x.toFixed(1)},${point.y.toFixed(1)}`
    }).join(' ')
  )
})

const hasCompare = computed(() => props.axes.some((axis) => axis.compareValue !== undefined && axis.compareValue !== null))

const ariaLabel = computed(() => {
  const parts = props.axes.map((axis) => `${axis.label} ${axis.value ?? '无数据'}`)
  return `雷达图，${parts.join('，')}`
})

function angleFor(index) {
  return (Math.PI * 2 * index) / Math.max(1, props.axes.length) - Math.PI / 2
}

function pointFor(index, valueRatio) {
  const angle = angleFor(index)
  return {
    x: center.value + Math.cos(angle) * radius.value * valueRatio,
    y: center.value + Math.sin(angle) * radius.value * valueRatio
  }
}

function ratio(value) {
  if (value === null || value === undefined) return 0
  return Math.max(0, Math.min(1, Number(value) / props.max))
}

function polygonFor(key) {
  return props.axes
    .map((axis, index) => {
      const point = pointFor(index, ratio(axis[key]))
      return `${point.x.toFixed(1)},${point.y.toFixed(1)}`
    })
    .join(' ')
}

function labelPoint(index) {
  const angle = angleFor(index)
  const x = center.value + Math.cos(angle) * (radius.value + 22)
  const y = center.value + Math.sin(angle) * (radius.value + 18)
  const cos = Math.cos(angle)
  const anchor = Math.abs(cos) < 0.2 ? 'middle' : cos > 0 ? 'start' : 'end'
  return { x, y, anchor }
}
</script>

<style scoped>
.radar {
  width: 100%;
  height: auto;
  overflow: visible;
}

.radar-area {
  transform-box: fill-box;
  transform-origin: center;
  animation: radar-in 760ms var(--ease-spring) 80ms both;
}

.radar-compare {
  animation: fade-in-soft 700ms var(--ease) 360ms both;
}

@keyframes radar-in {
  from {
    opacity: 0;
    transform: scale(0.55) rotate(-6deg);
  }
  to {
    opacity: 1;
    transform: none;
  }
}

.radar-label,
.radar-value {
  animation: fade-in-soft 600ms var(--ease) 420ms both;
}

.radar-label {
  font-size: 11px;
  font-weight: 600;
  fill: var(--ink-2);
  font-family: var(--font-sans);
}

.radar-value {
  font-size: 11px;
  fill: var(--ink-3);
  font-family: var(--font-mono);
}
</style>
