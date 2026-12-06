<template>
  <template v-if="isPublic">
    <RouterView />
  </template>

  <div v-else class="app-shell">
    <a class="skip-link" href="#main-content">跳到主要内容</a>

    <AppSidebar
      :open="navOpen"
      :collapsed="collapsed"
      @toggle="toggleSidebar"
      @close="navOpen = false"
    />

    <div v-if="isMobile && navOpen" class="nav-scrim" @click="navOpen = false"></div>

    <main id="main-content" class="main-area" tabindex="-1">
      <RouterView v-slot="{ Component }">
        <Transition name="page" mode="out-in">
          <KeepAlive :include="cachedViews" :max="4">
            <component :is="Component" @open-menu="navOpen = true" @go-create="goCreate" />
          </KeepAlive>
        </Transition>
      </RouterView>
    </main>
  </div>

  <AppToast />
  <ConfirmDialog />
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppSidebar from './components/AppSidebar.vue'
import AppToast from './components/AppToast.vue'
import ConfirmDialog from './components/ConfirmDialog.vue'
import { useMediaQuery } from './composables/useMediaQuery'
import { auth } from './stores/auth'
import { studio } from './stores/studio'
import { threads } from './stores/threads'

const route = useRoute()
const router = useRouter()
const isMobile = useMediaQuery('(max-width: 1024px)')
const navOpen = ref(true)
const collapsed = ref(readCollapsed())

const isPublic = computed(() => Boolean(route.meta.public))
const cachedViews = ['StudioView', 'OpsView', 'LibraryView', 'ConfigView']

function readCollapsed() {
  try {
    return localStorage.getItem('sidebarCollapsed') === '1'
  } catch {
    return false
  }
}

function toggleSidebar() {
  if (isMobile.value) {
    navOpen.value = !navOpen.value
    return
  }
  collapsed.value = !collapsed.value
  try {
    localStorage.setItem('sidebarCollapsed', collapsed.value ? '1' : '0')
  } catch {
    /* ignore */
  }
}

watch(isMobile, (mobile) => {
  navOpen.value = !mobile
})

watch(
  () => route.fullPath,
  () => {
    if (isMobile.value) navOpen.value = false
  }
)

function goCreate() {
  studio.reset()
  threads.refresh()
  router.push('/studio')
}

onMounted(() => {
  navOpen.value = !isMobile.value
})

// The sidebar state is intentionally cleared on logout.  Refresh it again
// whenever authentication is restored so a subsequent login loads the
// records belonging to the newly authenticated user instead of leaving the
// empty post-logout state on screen.
watch(
  () => auth.isAuthenticated,
  (isAuthenticated, _, onCleanup) => {
    if (isAuthenticated) {
      threads.refresh()
      const refreshPending = () => {
        if (!document.hidden && threads.hasPendingPublish) threads.refresh({ background: true })
      }
      const interval = window.setInterval(refreshPending, 5000)
      document.addEventListener('visibilitychange', refreshPending)
      onCleanup(() => {
        window.clearInterval(interval)
        document.removeEventListener('visibilitychange', refreshPending)
      })
    } else {
      threads.reset()
    }
  },
  { immediate: true }
)
</script>

<style scoped>
.main-area:focus {
  outline: none;
}
</style>
