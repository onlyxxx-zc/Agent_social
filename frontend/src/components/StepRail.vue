<template>
  <div class="stepper-bar">
    <ol class="stepper" aria-label="创作进度">
      <li v-for="(label, index) in steps" :key="label">
        <div
          class="step-btn"
          :class="{ 'is-active': index === current, 'is-done': isDone(index) }"
          :aria-current="index === current ? 'step' : undefined"
        >
          <span class="step-no">
            <AppIcon v-if="isDone(index) && index !== current" name="check" :size="12" :stroke-width="2.4" />
            <template v-else>{{ index + 1 }}</template>
          </span>
          <span class="step-label">{{ label }}</span>
        </div>
      </li>
    </ol>
  </div>
</template>

<script setup>
import AppIcon from './AppIcon.vue'

const props = defineProps({
  steps: { type: Array, required: true },
  current: { type: Number, default: 0 }
})

function isDone(index) {
  if (props.current === 4) return index < 4
  return index < props.current
}
</script>

<style scoped>
.step-label {
  overflow: hidden;
  text-overflow: ellipsis;
}

@media (max-width: 720px) {
  .step-label {
    display: none;
  }

  .stepper {
    gap: 2px;
  }

  .stepper li::after {
    width: 12px;
  }
}
</style>
