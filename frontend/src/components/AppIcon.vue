<template>
  <svg
    class="app-icon"
    :width="size"
    :height="size"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    :stroke-width="strokeWidth"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    focusable="false"
  >
    <template v-if="name === 'bag'">
      <path d="M6.75 7.5V6.25a3.25 3.25 0 0 1 6.5 0V7.5" />
      <path d="M4.6 7.5h10.8l-.68 8.3a1.3 1.3 0 0 1-1.3 1.2H6.58a1.3 1.3 0 0 1-1.3-1.2L4.6 7.5Z" />
    </template>
    <template v-else-if="name === 'plus'">
      <path d="M10 4.25v11.5M4.25 10h11.5" />
    </template>
    <template v-else-if="name === 'minus'">
      <path d="M4.25 10h11.5" />
    </template>
    <template v-else-if="name === 'spark' || name === 'sparkles'">
      <path d="M10 2.75 11.75 7.5 16.5 9.25 11.75 11 10 15.75 8.25 11 3.5 9.25 8.25 7.5 10 2.75Z" />
    </template>
    <template v-else-if="name === 'pen'">
      <path d="M13.8 3.6a1.85 1.85 0 0 1 2.6 2.6l-8.9 8.9-3.6.9.9-3.6 9-8.8Z" />
      <path d="m11.9 5.5 2.6 2.6" />
    </template>
    <template v-else-if="name === 'chart'">
      <path d="M3.5 15.5h13" />
      <path d="M5.75 15.5V10.5M10 15.5V5.5M14.25 15.5V8.25" />
    </template>
    <template v-else-if="name === 'activity'">
      <path d="M2.75 10.5h3l2-5 3 9 2-4h4.5" />
    </template>
    <template v-else-if="name === 'pie'">
      <path d="M10 3.25a6.75 6.75 0 1 0 6.75 6.75H10V3.25Z" />
      <path d="M12.75 3.6A6.75 6.75 0 0 1 16.4 7.25H12.75V3.6Z" />
    </template>
    <template v-else-if="name === 'target'">
      <circle cx="10" cy="10" r="6.5" />
      <circle cx="10" cy="10" r="3" />
      <path d="M10 10h.01" />
    </template>
    <template v-else-if="name === 'folder'">
      <path d="M3.25 5.75a1.5 1.5 0 0 1 1.5-1.5h3.1l1.5 1.75h5.9a1.5 1.5 0 0 1 1.5 1.5v6.75a1.5 1.5 0 0 1-1.5 1.5H4.75a1.5 1.5 0 0 1-1.5-1.5v-8.5Z" />
    </template>
    <template v-else-if="name === 'sliders'">
      <path d="M3.5 6h3.25M10.25 6h6.25M3.5 14h6.25M13.25 14h3.25" />
      <circle cx="8.5" cy="6" r="1.75" />
      <circle cx="11.5" cy="14" r="1.75" />
    </template>
    <template v-else-if="name === 'sidebar' || name === 'panel-left'">
      <rect x="3" y="3.5" width="14" height="13" rx="2" />
      <path d="M7.5 3.5v13" />
    </template>
    <template v-else-if="name === 'refresh'">
      <path d="M16 10a6 6 0 1 1-1.76-4.24" />
      <path d="M16 3.75v3.5h-3.5" />
    </template>
    <template v-else-if="name === 'trash'">
      <path d="M4.25 5.75h11.5M7.5 5.75V4.25a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1v1.5" />
      <path d="M5.75 5.75l.65 9.6a1.25 1.25 0 0 0 1.25 1.15h4.7a1.25 1.25 0 0 0 1.25-1.15l.65-9.6" />
    </template>
    <template v-else-if="name === 'logout'">
      <path d="M8 3.75H5a1.5 1.5 0 0 0-1.5 1.5v9.5a1.5 1.5 0 0 0 1.5 1.5h3" />
      <path d="M12.75 6.75 16 10l-3.25 3.25M16 10H8.25" />
    </template>
    <template v-else-if="name === 'search'">
      <circle cx="9" cy="9" r="5.25" />
      <path d="m13 13 3.25 3.25" />
    </template>
    <template v-else-if="name === 'check'">
      <path d="M4.5 10.4 8.1 14 15.5 6.2" />
    </template>
    <template v-else-if="name === 'check-circle'">
      <circle cx="10" cy="10" r="6.75" />
      <path d="m6.9 10.2 2.1 2.1 4.2-4.5" />
    </template>
    <template v-else-if="name === 'x-circle'">
      <circle cx="10" cy="10" r="6.75" />
      <path d="m7.5 7.5 5 5M12.5 7.5l-5 5" />
    </template>
    <template v-else-if="name === 'chevron-down'">
      <path d="M5.5 7.75 10 12.25l4.5-4.5" />
    </template>
    <template v-else-if="name === 'chevron-left'">
      <path d="M12.25 5.5 7.75 10l4.5 4.5" />
    </template>
    <template v-else-if="name === 'chevron-right'">
      <path d="M7.75 5.5 12.25 10l-4.5 4.5" />
    </template>
    <template v-else-if="name === 'arrow-up'">
      <path d="M10 15.5v-11M5.75 8.75 10 4.5l4.25 4.25" />
    </template>
    <template v-else-if="name === 'arrow-down'">
      <path d="M10 4.5v11M5.75 11.25 10 15.5l4.25-4.25" />
    </template>
    <template v-else-if="name === 'arrow-right'">
      <path d="M3.75 10h12.5M11.75 5.5 16.25 10l-4.5 4.5" />
    </template>
    <template v-else-if="name === 'trend-up'">
      <path d="M3.5 13.5 8 9l3 3 5.5-5.5" />
      <path d="M12.5 6.5h4v4" />
    </template>
    <template v-else-if="name === 'trend-down'">
      <path d="M3.5 6.5 8 11l3-3 5.5 5.5" />
      <path d="M12.5 13.5h4v-4" />
    </template>
    <template v-else-if="name === 'image'">
      <rect x="3" y="4" width="14" height="12" rx="2" />
      <circle cx="7.25" cy="8" r="1.15" />
      <path d="m4.5 14 3.5-3.5 2.5 2.5 2-2 3 3" />
    </template>
    <template v-else-if="name === 'download'">
      <path d="M10 3.75v8.5M6.75 9.25 10 12.5l3.25-3.25" />
      <path d="M4 14.5v1a1.25 1.25 0 0 0 1.25 1.25h9.5A1.25 1.25 0 0 0 16 15.5v-1" />
    </template>
    <template v-else-if="name === 'close'">
      <path d="M5.25 5.25 14.75 14.75M14.75 5.25 5.25 14.75" />
    </template>
    <template v-else-if="name === 'menu'">
      <path d="M3.5 5.5h13M3.5 10h13M3.5 14.5h13" />
    </template>
    <template v-else-if="name === 'more'">
      <circle cx="5" cy="10" r="1" fill="currentColor" stroke="none" />
      <circle cx="10" cy="10" r="1" fill="currentColor" stroke="none" />
      <circle cx="15" cy="10" r="1" fill="currentColor" stroke="none" />
    </template>
    <template v-else-if="name === 'eye'">
      <path d="M2.75 10s2.6-4.5 7.25-4.5S17.25 10 17.25 10s-2.6 4.5-7.25 4.5S2.75 10 2.75 10Z" />
      <circle cx="10" cy="10" r="2" />
    </template>
    <template v-else-if="name === 'eye-off'">
      <path d="M3.25 3.25 16.75 16.75" />
      <path d="M8.5 5.7A7.8 7.8 0 0 1 10 5.5c4.65 0 7.25 4.5 7.25 4.5a13.2 13.2 0 0 1-2.55 2.95" />
      <path d="M11.9 14.2A7.5 7.5 0 0 1 10 14.5c-4.65 0-7.25-4.5-7.25-4.5a13.4 13.4 0 0 1 3.1-3.35" />
    </template>
    <template v-else-if="name === 'link'">
      <path d="M8.5 11.5 11.5 8.5" />
      <path d="M7.2 12.8a2.8 2.8 0 0 1 0-4l1.6-1.6a2.8 2.8 0 0 1 4 0" />
      <path d="M12.8 7.2a2.8 2.8 0 0 1 0 4l-1.6 1.6a2.8 2.8 0 0 1-4 0" />
    </template>
    <template v-else-if="name === 'terminal'">
      <rect x="3" y="4" width="14" height="12" rx="2" />
      <path d="m6.5 8.25 2.25 1.75-2.25 1.75M10.5 12h3" />
    </template>
    <template v-else-if="name === 'alert'">
      <circle cx="10" cy="10" r="6.75" />
      <path d="M10 6.75v3.75M10 13.25h.01" />
    </template>
    <template v-else-if="name === 'info'">
      <circle cx="10" cy="10" r="6.75" />
      <path d="M10 9v4.25M10 6.75h.01" />
    </template>
    <template v-else-if="name === 'send'">
      <path d="M16.5 3.5 9.25 10.75" />
      <path d="M16.5 3.5 12 16.5l-2.75-5.75L3.5 8l13-4.5Z" />
    </template>
    <template v-else-if="name === 'arrow-up-right' || name === 'external'">
      <path d="M6.25 13.75 13.75 6.25M7.5 6.25h6.25v6.25" />
    </template>
    <template v-else-if="name === 'qr'">
      <rect x="3.5" y="3.5" width="4.75" height="4.75" rx="0.75" />
      <rect x="11.75" y="3.5" width="4.75" height="4.75" rx="0.75" />
      <rect x="3.5" y="11.75" width="4.75" height="4.75" rx="0.75" />
      <path d="M11.75 11.75h1.5v1.5h-1.5zM14.75 11.75h1.75v4.75h-4.75v-1.75" />
    </template>
    <template v-else-if="name === 'calendar'">
      <rect x="3.25" y="4.75" width="13.5" height="12" rx="2" />
      <path d="M3.25 8.25h13.5M6.75 3.5v2.5M13.25 3.5v2.5" />
    </template>
    <template v-else-if="name === 'clock'">
      <circle cx="10" cy="10" r="6.75" />
      <path d="M10 6.25V10l2.5 1.5" />
    </template>
    <template v-else-if="name === 'filter'">
      <path d="M3.25 5.25h13.5M5.75 10h8.5M8.25 14.75h3.5" />
    </template>
    <template v-else-if="name === 'layers'">
      <path d="m10 3.25 6.25 3.25L10 9.75 3.75 6.5 10 3.25Z" />
      <path d="m4.5 9.75 5.5 2.85 5.5-2.85M4.5 13l5.5 2.85L15.5 13" />
    </template>
    <template v-else-if="name === 'users'">
      <circle cx="7.75" cy="7.5" r="2.5" />
      <path d="M3.5 15.5c0-2.2 1.9-4 4.25-4s4.25 1.8 4.25 4" />
      <path d="M13 5.4a2.4 2.4 0 0 1 0 4.2M14.5 11.8c1.2.5 2 1.9 2 3.7" />
    </template>
    <template v-else-if="name === 'file-text'">
      <path d="M5 3.25h6l4 4v9.5H5V3.25Z" />
      <path d="M11 3.5v4h3.75M7.5 11h5M7.5 13.75h5" />
    </template>
    <template v-else-if="name === 'copy'">
      <rect x="7" y="7" width="9.25" height="9.25" rx="1.75" />
      <path d="M13 4.75A1.75 1.75 0 0 0 11.25 3H5.5A1.75 1.75 0 0 0 3.75 4.75v5.75A1.75 1.75 0 0 0 5.5 12.25" />
    </template>
    <template v-else-if="name === 'grid'">
      <rect x="3.5" y="3.5" width="5.5" height="5.5" rx="1" />
      <rect x="11" y="3.5" width="5.5" height="5.5" rx="1" />
      <rect x="3.5" y="11" width="5.5" height="5.5" rx="1" />
      <rect x="11" y="11" width="5.5" height="5.5" rx="1" />
    </template>
  </svg>
</template>

<script setup>
defineProps({
  name: { type: String, required: true },
  size: { type: [Number, String], default: 16 },
  strokeWidth: { type: [Number, String], default: 1.65 }
})
</script>

<style scoped>
.app-icon {
  display: block;
  flex: none;
}
</style>
