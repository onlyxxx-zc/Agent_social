<template>
  <div class="bar-list">
    <p v-if="!items.length" class="bar-empty">{{ emptyText }}</p>
    <ol v-else class="bar-rows">
      <li v-for="(item, index) in items" :key="item.id || item.label" :style="{ '--i': index }">
        <component
          :is="interactive ? 'button' : 'div'"
          :type="interactive ? 'button' : undefined"
          class="bar-row"
          :class="{ 'is-interactive': interactive }"
          @click="interactive && $emit('select', item)"
        >
          <span v-if="showRank" class="bar-rank mono">{{ String(index + 1).padStart(2, '0') }}</span>
          <span class="bar-label" :title="item.label">{{ item.label }}</span>
          <span class="bar-track">
            <span
              class="bar-fill"
              :style="{ '--w': widthFor(item.value), background: item.color || color }"
            ></span>
          </span>
          <span class="bar-value num">{{ formatter(item.value) }}</span>
        </component>
      </li>
    </ol>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  items: { type: Array, default: () => [] },
  max: { type: Number, default: 0 },
  color: { type: String, default: 'var(--chart-1)' },
  formatter: { type: Function, default: (value) => Number(value || 0).toLocaleString('zh-CN') },
  showRank: { type: Boolean, default: false },
  interactive: { type: Boolean, default: false },
  emptyText: { type: String, default: '暂无数据' }
})

defineEmits(['select'])

const peak = computed(() => {
  if (props.max) return props.max
  return Math.max(1, ...props.items.map((item) => Number(item.value) || 0))
})

function widthFor(value) {
  const ratio = Math.max(0.02, Math.min(1, (Number(value) || 0) / peak.value))
  return `${(ratio * 100).toFixed(1)}%`
}
</script>

<style scoped>
.bar-rows {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.bar-rows li {
  animation: fade-up 480ms var(--ease) both;
  animation-delay: calc(var(--i, 0) * 45ms);
}

.bar-row {
  width: 100%;
  display: grid;
  grid-template-columns: minmax(90px, 1.15fr) minmax(80px, 1.6fr) auto;
  align-items: center;
  gap: 10px;
  padding: 7px 6px;
  border: 0;
  border-radius: var(--r-sm);
  background: transparent;
  text-align: left;
}

.bar-row.is-interactive {
  cursor: pointer;
  transition: background var(--dur-fast) var(--ease);
}

.bar-row.is-interactive:hover {
  background: var(--bg-subtle);
}

.bar-rank {
  font-size: var(--text-2xs);
  font-weight: 700;
  color: var(--ink-4);
  width: 18px;
}

.bar-row:has(.bar-rank) {
  grid-template-columns: 18px minmax(80px, 1.15fr) minmax(70px, 1.5fr) auto;
}

.bar-label {
  font-size: var(--text-xs);
  color: var(--ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.bar-track {
  height: 7px;
  border-radius: var(--r-pill);
  background: var(--bg-inset);
  overflow: hidden;
}

.bar-fill {
  display: block;
  height: 100%;
  width: var(--w);
  border-radius: var(--r-pill);
  animation: bar-grow 520ms var(--ease) both;
  transform-origin: left center;
}

.bar-value {
  font-size: var(--text-xs);
  font-weight: 650;
  color: var(--ink);
  min-width: 42px;
  text-align: right;
}

.bar-empty {
  padding: 18px 0;
  text-align: center;
  font-size: var(--text-xs);
  color: var(--ink-4);
}

@keyframes bar-grow {
  from {
    transform: scaleX(0.02);
  }
  to {
    transform: scaleX(1);
  }
}

@media (max-width: 560px) {
  .bar-row,
  .bar-row:has(.bar-rank) {
    grid-template-columns: minmax(70px, 1.2fr) minmax(50px, 1fr) auto;
    gap: 8px;
  }

  .bar-rank {
    display: none;
  }
}
</style>
