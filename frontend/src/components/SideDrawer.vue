<template>
  <Teleport to="body">
    <Transition name="drawer-fade">
      <div v-if="open" class="drawer-scrim" @click.self="$emit('close')">
        <aside
          ref="panelRef"
          class="drawer-panel"
          role="dialog"
          aria-modal="true"
          :aria-labelledby="titleId"
          tabindex="-1"
        >
          <header class="modal-head">
            <div>
              <h2 :id="titleId" class="panel-title">{{ title }}</h2>
              <p v-if="subtitle" class="panel-sub">{{ subtitle }}</p>
            </div>
            <button type="button" class="icon-btn" aria-label="关闭" @click="$emit('close')">
              <AppIcon name="close" :size="16" />
            </button>
          </header>
          <div class="drawer-body">
            <slot />
          </div>
          <footer v-if="$slots.footer" class="modal-foot">
            <slot name="footer" />
          </footer>
        </aside>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { computed, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { useOverlay } from '@/composables/useOverlay'

const props = defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, required: true },
  subtitle: { type: String, default: '' }
})

const panelRef = ref(null)
const titleId = `drawer-${Math.random().toString(36).slice(2, 8)}`
const emit = defineEmits(['close'])

useOverlay(
  computed(() => props.open),
  panelRef,
  () => emit('close')
)
</script>

<style scoped>
.drawer-fade-enter-active,
.drawer-fade-leave-active {
  transition: opacity var(--dur) var(--ease);
}

.drawer-fade-enter-from,
.drawer-fade-leave-to {
  opacity: 0;
}
</style>
