<template>
  <Teleport to="body">
    <Transition name="fade">
      <div v-if="confirmState.open" class="modal-scrim" @click.self="resolveConfirm(false)">
        <div
          ref="dialogRef"
          class="modal-box confirm-box"
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="confirm-title"
          aria-describedby="confirm-desc"
          tabindex="-1"
        >
          <div class="confirm-body">
            <div class="confirm-icon" :class="{ 'is-danger': isDanger }">
              <AppIcon :name="isDanger ? 'alert' : 'info'" :size="18" />
            </div>
            <div class="confirm-copy">
              <h2 id="confirm-title" class="confirm-title">{{ confirmState.options.title }}</h2>
              <p v-if="confirmState.options.description" id="confirm-desc" class="confirm-desc">
                {{ confirmState.options.description }}
              </p>
            </div>
          </div>
          <div class="modal-foot">
            <button type="button" class="btn btn-secondary" :data-autofocus="confirmState.options.focusCancel ? '' : null" @click="resolveConfirm(false)">
              {{ confirmState.options.cancelText }}
            </button>
            <button
              ref="confirmBtnRef"
              type="button"
              class="btn"
              :class="isDanger ? 'btn-primary btn-danger-solid' : 'btn-primary'"
              :data-autofocus="confirmState.options.focusCancel ? null : ''"
              @click="resolveConfirm(true)"
            >
              {{ confirmState.options.confirmText }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { computed, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { confirmState, resolveConfirm } from '@/stores/confirm'
import { useOverlay } from '@/composables/useOverlay'

const dialogRef = ref(null)
const confirmBtnRef = ref(null)
const isDanger = computed(() => confirmState.options.tone === 'danger')

useOverlay(
  computed(() => confirmState.open),
  dialogRef,
  () => resolveConfirm(false)
)
</script>

<style scoped>
.confirm-box {
  width: min(420px, 100%);
}

.confirm-body {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 22px 22px 6px;
}

.confirm-icon {
  width: 36px;
  height: 36px;
  flex: none;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--info-soft);
  color: var(--info);
}

.confirm-icon.is-danger {
  background: var(--danger-soft);
  color: var(--danger);
}

.confirm-copy {
  min-width: 0;
}

.confirm-title {
  font-size: var(--text-md);
  font-weight: 650;
  line-height: 1.4;
}

.confirm-desc {
  margin-top: 5px;
  font-size: var(--text-sm);
  line-height: 1.6;
  color: var(--ink-3);
}

.btn-danger-solid {
  background: var(--danger);
  border-color: var(--danger);
}

.btn-danger-solid:hover:not(:disabled) {
  background: #a52323;
  border-color: #a52323;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity var(--dur) var(--ease);
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
