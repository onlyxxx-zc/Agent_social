<template>
  <span class="animated-number">{{ text }}</span>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps({
  value: { type: Number, default: 0 },
  format: { type: Function, default: (value) => Math.round(value).toLocaleString('zh-CN') },
  duration: { type: Number, default: 720 }
})

const current = ref(props.value)
let frame = 0
let startTime = 0
let from = props.value
let to = props.value

const text = computed(() => props.format(current.value))

const reduceMotion = () =>
  typeof window !== 'undefined' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

function tick(now) {
  if (!startTime) startTime = now
  const progress = Math.min(1, (now - startTime) / props.duration)
  const eased = 1 - Math.pow(1 - progress, 3)
  current.value = from + (to - from) * eased
  if (progress < 1) {
    frame = requestAnimationFrame(tick)
  } else {
    current.value = to
    frame = 0
  }
}

function animate(next, previous) {
  if (frame) cancelAnimationFrame(frame)
  if (reduceMotion() || !Number.isFinite(next)) {
    current.value = next
    return
  }
  from = Number.isFinite(previous) ? previous : next
  to = next
  startTime = 0
  frame = requestAnimationFrame(tick)
}

watch(
  () => props.value,
  (next, previous) => animate(Number(next) || 0, Number(previous) || 0),
  { immediate: true }
)

onBeforeUnmount(() => {
  if (frame) cancelAnimationFrame(frame)
})
</script>

<style scoped>
.animated-number {
  font-variant-numeric: tabular-nums;
}
</style>
