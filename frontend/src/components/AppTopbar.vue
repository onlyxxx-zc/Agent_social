<template>
  <header class="topbar">
    <div class="topbar-left">
      <button
        type="button"
        class="icon-btn menu-trigger"
        aria-label="打开导航"
        @click="$emit('open-menu')"
      >
        <AppIcon name="menu" :size="18" />
      </button>
      <h1 class="topbar-title">{{ title }}</h1>
      <template v-if="$slots.tabs">
        <span class="topbar-divider" aria-hidden="true"></span>
        <slot name="tabs" />
      </template>
    </div>
    <div v-if="$slots.actions" class="topbar-right">
      <slot name="actions" />
    </div>
  </header>
</template>

<script setup>
import AppIcon from './AppIcon.vue'

defineProps({
  title: { type: String, required: true }
})

defineEmits(['open-menu'])
</script>
