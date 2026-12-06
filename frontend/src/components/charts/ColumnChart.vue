<template>
  <div class="column-chart">
    <div class="chart-legend">
      <span v-for="item in series" :key="item.label" class="legend-item">
        <span class="legend-dot" :style="{ background: item.color }"></span>
        {{ item.label }}
      </span>
    </div>

    <div class="plot-wrap">
      <div class="y-axis" :style="{ height: height + 'px' }">
        <span v-for="tick in ticks" :key="tick" class="y-tick num">{{ formatCompact(tick) }}</span>
      </div>

      <div class="plot">
        <div class="grid" :style="{ height: height + 'px' }">
          <span v-for="i in 5" :key="i" class="grid-line"></span>
        </div>

        <div class="groups" :style="{ height: height + 'px' }">
          <div v-for="(label, index) in labels" :key="label + index" class="group" :style="{ '--i': index }">
            <div class="bars">
              <div
                v-for="item in series"
                :key="item.label"
                class="bar"
                :style="{ height: heightFor(item.values[index]), background: item.color }"
                role="img"
                :aria-label="`${label} ${item.label} ${formatter(item.values[index])}`"
              >
                <span class="bar-tip num">{{ formatter(item.values[index]) }}</span>
              </div>
            </div>
            <span class="x-label">{{ label }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { formatCompact } from '@/utils/format'

const props = defineProps({
  labels: { type: Array, default: () => [] },
  series: { type: Array, default: () => [] },
  height: { type: Number, default: 170 },
  formatter: { type: Function, default: (value) => Number(value || 0).toLocaleString('zh-CN') }
})

const maxValue = computed(() => {
  const values = props.series.flatMap((item) => item.values.map((value) => Number(value) || 0))
  return Math.max(1, ...values)
})

const ticks = computed(() => {
  const max = maxValue.value
  return [max, max * 0.75, max * 0.5, max * 0.25, 0]
})

function heightFor(value) {
  const ratio = Math.max(0, Math.min(1, (Number(value) || 0) / maxValue.value))
  return `${Math.max(ratio * 100, value > 0 ? 3 : 0)}%`
}
</script>

<style scoped>
.column-chart {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.chart-legend {
  display: flex;
  align-items: center;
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
  border-radius: 2px;
  flex: none;
}

.plot-wrap {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.y-axis {
  width: 34px;
  flex: none;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding-bottom: 20px;
  text-align: right;
}

.y-tick {
  font-size: 10px;
  color: var(--chart-axis);
  line-height: 1;
  transform: translateY(-3px);
}

.plot {
  position: relative;
  flex: 1;
  min-width: 0;
}

.grid {
  position: absolute;
  inset: 0 0 20px 0;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  pointer-events: none;
}

.grid-line {
  height: 1px;
  background: var(--chart-grid);
}

.groups {
  position: relative;
  display: flex;
  align-items: stretch;
  justify-content: space-around;
  gap: 6px;
}

.group {
  flex: 1;
  min-width: 0;
  height: 100%;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
}

.bars {
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  gap: 4px;
  width: 100%;
}

.bar {
  width: min(18px, 38%);
  border-radius: 3px 3px 0 0;
  position: relative;
  transition: opacity var(--dur) var(--ease);
  animation: grow-y 520ms var(--ease) both;
  animation-delay: calc(var(--i, 0) * 55ms);
  transform-origin: bottom center;
}

.bar:hover {
  opacity: 0.82;
}

.bar-tip {
  position: absolute;
  bottom: calc(100% + 5px);
  left: 50%;
  transform: translateX(-50%);
  padding: 3px 6px;
  border-radius: 5px;
  background: var(--bg-inverse);
  color: #fff;
  font-size: 10px;
  white-space: nowrap;
  opacity: 0;
  pointer-events: none;
  transition: opacity var(--dur) var(--ease);
  z-index: 2;
}

.bar:hover .bar-tip {
  opacity: 1;
}

.x-label {
  height: 20px;
  line-height: 20px;
  text-align: center;
  font-size: 10.5px;
  color: var(--chart-axis);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

@keyframes column-grow {
  from {
    transform: scaleY(0.02);
  }
  to {
    transform: scaleY(1);
  }
}
</style>
