<template>
  <div class="donut" :style="{ width: size + 'px', height: size + 'px' }">
    <svg
      :viewBox="`0 0 ${size} ${size}`"
      role="img"
      :aria-label="ariaLabel"
      class="donut-svg"
    >
      <circle
        :cx="size / 2"
        :cy="size / 2"
        :r="radius"
        fill="none"
        stroke="var(--bg-inset)"
        :stroke-width="thickness"
      />
      <circle
        v-for="(segment, index) in visibleSegments"
        :key="segment.label"
        :cx="size / 2"
        :cy="size / 2"
        :r="radius"
        fill="none"
        :stroke="segment.color"
        :stroke-width="activeIndex === index ? thickness + 3 : thickness"
        :stroke-dasharray="`${segment.length} ${circumference - segment.length}`"
        :stroke-dashoffset="-segment.offset"
        stroke-linecap="butt"
        class="donut-segment"
        :class="{ 'is-dimmed': activeIndex !== null && activeIndex !== index }"
        :transform="`rotate(-90 ${size / 2} ${size / 2})`"
        @mouseenter="activeIndex = index"
        @mouseleave="activeIndex = null"
      />
    </svg>

    <div class="donut-center">
      <template v-if="activeSegment">
        <span class="donut-value num">{{ formatter(activeSegment.value) }}</span>
        <span class="donut-label">{{ activeSegment.label }}</span>
      </template>
      <template v-else>
        <span class="donut-value num">{{ centerValue }}</span>
        <span class="donut-label">{{ centerLabel }}</span>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'

const props = defineProps({
  segments: { type: Array, default: () => [] },
  size: { type: Number, default: 168 },
  thickness: { type: Number, default: 16 },
  centerLabel: { type: String, default: '总计' },
  centerValue: { type: [String, Number], default: '—' },
  formatter: { type: Function, default: (value) => Number(value || 0).toLocaleString('zh-CN') }
})

const activeIndex = ref(null)

const radius = computed(() => (props.size - props.thickness) / 2)
const circumference = computed(() => 2 * Math.PI * radius.value)

const visibleSegments = computed(() => {
  const items = props.segments.filter((item) => Number(item.value) > 0)
  const total = items.reduce((sum, item) => sum + Number(item.value), 0) || 1
  let offset = 0
  return items.map((item) => {
    const length = (Number(item.value) / total) * circumference.value
    const segment = { ...item, length, offset }
    offset += length
    return segment
  })
})

const activeSegment = computed(() =>
  activeIndex.value === null ? null : visibleSegments.value[activeIndex.value] || null
)

const ariaLabel = computed(() => {
  const parts = visibleSegments.value.map((item) => `${item.label} ${props.formatter(item.value)}`)
  return parts.length ? `占比环形图，${parts.join('，')}` : '占比环形图，暂无数据'
})
</script>

<style scoped>
.donut {
  position: relative;
  flex: none;
}

.donut-svg {
  width: 100%;
  height: 100%;
  overflow: visible;
  animation: donut-in 760ms var(--ease-spring) both;
  transform-origin: center;
}

@keyframes donut-in {
  from {
    opacity: 0;
    transform: rotate(-28deg) scale(0.9);
  }
  to {
    opacity: 1;
    transform: none;
  }
}

.donut-segment {
  transition:
    stroke-width var(--dur) var(--ease),
    opacity var(--dur) var(--ease);
  cursor: pointer;
}

.donut-segment.is-dimmed {
  opacity: 0.4;
}

.donut-center {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  pointer-events: none;
  gap: 2px;
}

.donut-value {
  font-size: var(--text-xl);
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.1;
}

.donut-label {
  font-size: var(--text-2xs);
  color: var(--ink-3);
}
</style>
