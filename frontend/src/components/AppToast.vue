<template>
  <div class="toast-host" role="status" aria-live="polite" aria-atomic="false">
    <TransitionGroup name="toast">
      <div
        v-for="item in toastState.items"
        :key="item.id"
        class="toast"
        :class="`toast-${item.type}`"
      >
        <AppIcon :name="iconName(item.type)" :size="15" />
        <span class="toast-text">{{ item.message }}</span>
        <button type="button" class="toast-close" aria-label="关闭提示" @click="dismissToast(item.id)">
          <AppIcon name="close" :size="12" />
        </button>
      </div>
    </TransitionGroup>
  </div>
</template>

<script setup>
import AppIcon from './AppIcon.vue'
import { dismissToast, toastState } from '@/stores/toast'

function iconName(type) {
  if (type === 'success') return 'check-circle'
  if (type === 'error') return 'alert'
  return 'info'
}
</script>

<style scoped>
.toast-text {
  min-width: 0;
  overflow-wrap: anywhere;
}

.toast-close {
  width: 20px;
  height: 20px;
  margin-left: 2px;
  padding: 0;
  border: 0;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.14);
  color: inherit;
  display: grid;
  place-items: center;
  flex: none;
}

.toast-close:hover {
  background: rgba(255, 255, 255, 0.26);
}

.toast-move,
.toast-enter-active,
.toast-leave-active {
  transition:
    opacity var(--dur) var(--ease),
    transform var(--dur) var(--ease);
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(8px) scale(0.97);
}

.toast-leave-active {
  position: absolute;
}
</style>
