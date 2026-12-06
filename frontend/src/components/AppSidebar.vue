<template>
  <aside
    class="sidebar"
    :class="{ 'is-collapsed': collapsed && !isMobile, 'is-open': open }"
    aria-label="侧边导航"
  >
    <div class="side-top">
      <div v-if="showLabels" class="brand-lockup">
        <span class="brand-mark"><AppIcon name="bag" :size="15" /></span>
        <span class="brand-title">电商产品运营助手</span>
      </div>
      <button
        type="button"
        class="icon-btn collapse-btn"
        :aria-label="isMobile ? '关闭导航' : collapsed ? '展开侧边栏' : '收起侧边栏'"
        :aria-expanded="isMobile ? open : !collapsed"
        @click="$emit('toggle')"
      >
        <AppIcon :name="isMobile ? 'close' : 'sidebar'" :size="17" />
      </button>
    </div>

    <div class="side-cta-wrap">
      <button type="button" class="side-new-btn" :title="showLabels ? undefined : '新建笔记'" @click="newWorkflow">
        <AppIcon name="plus" :size="16" />
        <span v-if="showLabels">新建笔记</span>
      </button>
    </div>

    <nav class="side-nav" aria-label="主导航">
      <RouterLink
        v-for="item in navItems"
        :key="item.to"
        :to="item.to"
        class="side-nav-item"
        active-class="is-active"
        :title="showLabels ? undefined : item.label"
        @click="onNavigate"
      >
        <AppIcon :name="item.icon" :size="17" />
        <span v-if="showLabels" class="nav-label">{{ item.label }}</span>
      </RouterLink>
    </nav>

    <section v-if="showLabels" class="side-section" aria-labelledby="history-heading">
      <div class="side-section-head">
        <h2 id="history-heading">历史记录</h2>
        <button
          type="button"
          class="icon-btn history-refresh"
          :class="{ spin: threads.loading }"
          aria-label="刷新历史记录"
          @click="threads.refresh()"
        >
          <AppIcon name="refresh" :size="13" />
        </button>
      </div>

      <div class="history-platforms" role="tablist" aria-label="按平台查看历史">
        <button
          v-for="tab in HISTORY_TABS"
          :key="tab.id"
          type="button"
          role="tab"
          class="history-tab"
          :class="{ 'is-active': threads.activePlatform === tab.id }"
          :aria-selected="threads.activePlatform === tab.id"
          @click="threads.setPlatform(tab.id)"
        >
          {{ tab.short || tab.label }}
        </button>
      </div>

      <div class="side-history">
        <p v-if="threads.loading && !threads.items.length" class="history-empty">正在读取历史记录…</p>
        <p v-else-if="threads.error" class="history-empty">
          历史记录暂时不可用
          <button type="button" class="history-retry" @click="threads.refresh()">重试</button>
        </p>
        <p v-else-if="!threads.activeProducts.length" class="history-empty">
          还没有{{ platformLabel }}的创作记录，从「新建笔记」开始第一条。
        </p>

        <div v-for="group in threads.activeProducts" :key="group.product_name" class="history-group">
          <button
            type="button"
            class="history-group-label"
            :aria-expanded="!threads.isCollapsed(group.product_name)"
            @click="threads.toggleGroup(group.product_name)"
          >
            <AppIcon
              name="chevron-down"
              :size="12"
              :class="{ 'is-collapsed': threads.isCollapsed(group.product_name) }"
            />
            <span class="truncate">{{ group.product_name }}</span>
            <span class="history-count num">{{ group.threads.length }}</span>
          </button>

          <ul v-show="!threads.isCollapsed(group.product_name)" class="history-list">
            <li
              v-for="thread in group.threads"
              :key="thread.thread_id"
              class="history-item"
              :class="{ 'is-active': studio.threadId === thread.thread_id }"
            >
              <button
                type="button"
                class="history-link"
                :aria-current="studio.threadId === thread.thread_id ? 'true' : undefined"
                @click="openThread(thread)"
              >
                <span class="history-title">{{ threadLabel(thread) }}</span>
                <span class="history-meta">
                  <span class="history-pill" :class="studio.threadPillClass(thread)">
                    {{ studio.threadPillLabel(thread) }}
                  </span>
                  <span>{{ formatWhen(thread.updated_at || thread.created_at) }}</span>
                </span>
              </button>
              <button
                type="button"
                class="history-delete"
                :aria-label="`删除 ${threadLabel(thread)}`"
                @click.stop="removeThread(thread)"
              >
                <AppIcon name="trash" :size="13" />
              </button>
            </li>
          </ul>
        </div>
      </div>
    </section>

    <div class="side-foot">
      <div class="user-pill">
        <span class="user-orb">{{ auth.initial }}</span>
        <span v-if="showLabels" class="user-copy">
          <span class="user-name">{{ auth.displayName }}</span>
          <span class="user-role">运营工作台</span>
        </span>
        <button
          v-if="showLabels"
          type="button"
          class="icon-btn user-more"
          aria-label="退出登录"
          title="退出登录"
          @click="handleLogout"
        >
          <AppIcon name="logout" :size="15" />
        </button>
      </div>
    </div>
  </aside>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from './AppIcon.vue'
import { auth } from '@/stores/auth'
import { studio } from '@/stores/studio'
import { threads } from '@/stores/threads'
import { askConfirm } from '@/stores/confirm'
import { useMediaQuery } from '@/composables/useMediaQuery'
import { HISTORY_TABS, styleLabel } from '@/utils/constants'
import { formatWhen } from '@/utils/format'

const props = defineProps({
  open: { type: Boolean, default: true },
  collapsed: { type: Boolean, default: false }
})

const emit = defineEmits(['toggle', 'close'])

const router = useRouter()
const route = useRoute()
const isMobile = useMediaQuery('(max-width: 1024px)')
const showLabels = computed(() => !props.collapsed || isMobile.value)

const navItems = [
  { to: '/studio', label: '内容创作', icon: 'pen' },
  { to: '/ops', label: '运营数据', icon: 'chart' },
  { to: '/library', label: '产品资料', icon: 'folder' },
  { to: '/config', label: '系统配置', icon: 'sliders' }
]

const platformLabel = computed(
  () => HISTORY_TABS.find((tab) => tab.id === threads.activePlatform)?.label || ''
)

function threadLabel(thread) {
  return (thread.topic_direction || '').trim() || '未命名'
}

function onNavigate() {
  if (isMobile.value) emit('close')
}

function newWorkflow() {
  studio.reset()
  threads.refresh()
  if (route.name !== 'studio') router.push('/studio')
  onNavigate()
}

function openThread(thread) {
  if (route.name !== 'studio') router.push('/studio')
  studio.openThread(thread.thread_id)
  onNavigate()
}

async function removeThread(thread) {
  const ok = await askConfirm({
    title: '删除这条创作记录？',
    description: `《${threadLabel(thread)}》的文案、配图与发布记录都会被移除，该操作不可撤销。`,
    confirmText: '删除记录',
    tone: 'danger'
  })
  if (!ok) return
  const removed = await threads.remove(thread.thread_id)
  if (removed && studio.threadId === thread.thread_id) studio.reset()
}

function handleLogout() {
  auth.signOut()
  threads.reset()
  studio.reset()
  router.replace({ name: 'login' })
}
</script>

<style scoped>
.collapse-btn {
  flex: none;
}

.sidebar.is-collapsed .side-top {
  justify-content: center;
  padding: 0;
}

.history-refresh {
  width: 24px;
  height: 24px;
}

.history-platforms {
  display: flex;
  gap: 2px;
  margin: 0 10px 6px;
  padding: 3px;
  border-radius: var(--r-sm);
  background: var(--bg-inset);
}

.history-tab {
  flex: 1;
  height: 24px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--ink-3);
  font-size: var(--text-2xs);
  font-weight: 600;
}

.history-tab.is-active {
  background: var(--bg-surface);
  color: var(--ink);
  box-shadow: var(--shadow-xs);
}

.history-group-label {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 7px 8px 5px;
  border: 0;
  background: transparent;
  color: var(--ink-3);
  font-size: var(--text-2xs);
  font-weight: 600;
  text-align: left;
}

.history-group-label:hover {
  color: var(--ink);
}

.history-group-label svg {
  transition: transform var(--dur) var(--ease);
}

.history-group-label svg.is-collapsed {
  transform: rotate(-90deg);
}

.history-count {
  margin-left: auto;
  color: var(--ink-4);
  font-weight: 500;
}

.history-list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.history-pill {
  padding: 1px 5px;
  border-radius: 4px;
  font-size: 10px;
  font-weight: 600;
  background: var(--bg-inset);
  color: var(--ink-3);
}

.history-pill.is-live {
  background: var(--info-soft);
  color: var(--info);
}

.history-pill.is-done {
  background: var(--ok-soft);
  color: var(--ok);
}

.history-retry {
  display: inline;
  margin-left: 4px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--accent-strong);
  font-size: inherit;
  font-weight: 600;
  text-decoration: underline;
  text-underline-offset: 2px;
}

.user-more {
  width: 26px;
  height: 26px;
  flex: none;
}
</style>
