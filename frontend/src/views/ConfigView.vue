<template>
  <div class="view-shell">
    <AppTopbar title="系统配置" @open-menu="$emit('open-menu')">
      <template #tabs>
        <div class="topbar-tabs" role="tablist" aria-label="配置分区">
          <button
            v-for="(tab, index) in CONFIG_TABS"
            :key="tab.id"
            :ref="(el) => setTabRef(el, index)"
            type="button"
            role="tab"
            class="topbar-tab"
            :class="{ 'is-active': activeSection === tab.id }"
            :aria-selected="activeSection === tab.id"
            :tabindex="activeSection === tab.id ? 0 : -1"
            @click="activeSection = tab.id"
            @keydown="onTabKey($event, index)"
          >
            {{ tab.label }}
          </button>
        </div>
      </template>

      <template #actions>
        <span v-if="saved" class="badge badge-ok">已保存生效</span>
        <button
          v-if="activeSection !== 'accounts'"
          type="button"
          class="btn btn-primary btn-sm"
          :disabled="saving || testing"
          @click="save()"
        >
          {{ saving ? '保存中…' : '保存配置' }}
        </button>
      </template>
    </AppTopbar>

    <div class="view-scroll">
      <div class="container-studio stack-lg">
        <div v-if="error" class="cfg-error" role="alert">
          <AppIcon name="alert" :size="16" />
          <span>{{ error }}</span>
        </div>

        <template v-if="activeSection === 'accounts'">
          <div class="page-intro">
            <div>
              <h2 class="page-h1">平台账号连接</h2>
              <p class="page-desc">扫码绑定小红书、抖音与公众号后，笔记发布和运营数据同步均走你的自有账号会话。</p>
            </div>
          </div>

          <div class="account-grid stagger">
            <article v-for="account in accounts" :key="account.platform" class="panel account-card">
              <div class="account-head">
                <div class="account-title">
                  <span class="status-dot" :class="'plat-' + account.platform"></span>
                  <h3>{{ account.label }}</h3>
                </div>
                <span class="badge" :class="statusBadgeClass(account)">{{ statusText(account) }}</span>
              </div>

              <div v-if="account.platform === 'douyin' && account.state === 'waiting_scan'" class="account-qr-box is-loading" role="status" aria-live="polite">
                <span class="field-hint">{{ account.message || '请在独立登录窗口中扫码并确认' }}。请在独立登录窗口继续账号验证；成功后会自动保存到项目。</span>
                <a class="btn btn-sm btn-secondary" :href="douyinLoginWindowUrl" target="_blank" rel="noopener">重新打开独立登录窗口</a>
              </div>
              <div v-else-if="qr[account.platform] && !account.message.startsWith('已扫码') && !account.message.startsWith('已确认')" class="account-qr-box">
                <img :src="qr[account.platform]" :alt="account.label + ' 登录二维码'" />
                <span class="field-hint">请用{{ account.label }} App 扫码，扫完在手机上点「确认登录」</span>
              </div>
              <div v-else-if="account.state === 'waiting_scan' && (account.message.startsWith('已扫码') || account.message.startsWith('已确认'))" class="account-qr-box is-loading" role="status" aria-live="polite">
                <span class="field-hint">{{ account.message }}。验证通过后此页会自动更新。</span>
              </div>
              <div v-else-if="account.state === 'waiting_scan' && !account.has_qr" class="account-qr-box is-loading">
                <span class="qr-skeleton" aria-hidden="true"></span>
                <span class="field-hint">正在打开登录页，首次约 15 秒…</span>
              </div>
              <div v-else-if="['error', 'expired'].includes(account.state)" class="account-error" role="alert">
                <AppIcon name="alert" :size="16" />
                <span>{{ account.message || (account.state === 'expired' ? '二维码已过期，请重新连接。' : '连接暂时失败，请重试。') }}</span>
              </div>
              <p v-else class="field-hint">
                {{ account.state === 'connected' ? '当前会话可用，支持自动发布与创作者后台数据采集。' : '点击下方按钮在服务端拉起登录二维码。' }}
              </p>

              <div class="account-foot">
                <button
                  type="button"
                  class="btn btn-sm"
                  :class="account.state === 'connected' ? 'btn-secondary' : 'btn-primary'"
                  :disabled="connecting === account.platform"
                  @click="connect(account.platform)"
                >
                  <AppIcon name="qr" :size="14" />
                  {{ connecting === account.platform ? '打开中…' : account.state === 'connected' ? '重新扫码' : account.platform === 'douyin' ? '打开独立登录窗口' : '扫码连接' }}
                </button>
              </div>
            </article>
          </div>

          <section class="panel connect-help animate-in" style="--delay: 140ms">
            <div class="panel-head">
              <div>
                <h3 class="panel-title">连接说明</h3>
                <p class="panel-sub">登录会话保存在服务端，仅用于你自己的账号发布与数据采集</p>
              </div>
            </div>
            <div class="help-grid">
              <div class="help-item">
                <span class="help-no mono">01</span>
                <strong>点击扫码连接</strong>
                <p>抖音会打开独立登录窗口；其他平台在此页显示官方二维码。</p>
              </div>
              <div class="help-item">
                <span class="help-no mono">02</span>
                <strong>扫码并确认</strong>
                <p>在独立窗口中用抖音 App 扫码确认，登录态会自动保存。</p>
              </div>
              <div class="help-item">
                <span class="help-no mono">03</span>
                <strong>自动复用会话</strong>
                <p>连接成功后，发布与数据同步都会复用该会话，无需重复登录。</p>
              </div>
            </div>
            <p class="help-note">
              <AppIcon name="info" :size="14" />
              会话文件存放于服务端 data/platform_sessions，不会上传到第三方；如遇平台风控，可随时断开后重新扫码。
            </p>
          </section>
        </template>

        <form v-else class="stack-lg stagger" novalidate @submit.prevent="save()">
          <section v-for="group in visibleGroups" :key="group.group" class="panel">
            <div class="panel-head">
              <div>
                <h3 class="panel-title">{{ group.group }}</h3>
                <p class="panel-sub">{{ groupDesc(group.group) }}</p>
              </div>
            </div>

            <div class="cfg-fields">
              <div
                v-for="field in group.fields"
                :key="field.key"
                class="cfg-row"
                :class="{ 'is-switch': field.kind === 'bool' }"
              >
                <div class="cfg-row-info">
                  <label class="field-label" :for="'cfg-' + field.key">{{ field.label }}</label>
                  <span v-if="field.hint" class="field-hint">{{ field.hint }}</span>
                  <span v-if="field.test && checks[field.test]" class="check-pill" :class="checkClass(field.test)">
                    {{ checkText(field.test) }}
                  </span>
                </div>

                <div class="cfg-row-control">
                  <label v-if="field.kind === 'bool'" class="toggle-switch">
                    <input
                      :id="'cfg-' + field.key"
                      :checked="draft[field.key] === 'true'"
                      type="checkbox"
                      @change="draft[field.key] = $event.target.checked ? 'true' : 'false'; saved = false"
                    />
                    <span class="toggle-track"></span>
                  </label>

                  <div v-else class="cfg-input-group">
                    <div class="cfg-input-wrap">
                      <input
                        :id="'cfg-' + field.key"
                        v-model="draft[field.key]"
                        class="input"
                        :class="{ 'has-eye': field.secret }"
                        :type="field.secret && !revealed[field.key] ? 'password' : 'text'"
                        autocomplete="off"
                        @input="saved = false"
                      />
                      <button
                        v-if="field.secret"
                        type="button"
                        class="icon-btn eye-btn"
                        :aria-label="revealed[field.key] ? '隐藏密钥' : '显示密钥'"
                        :aria-pressed="Boolean(revealed[field.key])"
                        @click="revealed[field.key] = !revealed[field.key]"
                      >
                        <AppIcon :name="revealed[field.key] ? 'eye-off' : 'eye'" :size="15" />
                      </button>
                    </div>
                    <button
                      v-if="field.test"
                      type="button"
                      class="btn btn-secondary"
                      :disabled="testing"
                      @click="testOne(field.test)"
                    >
                      {{ testingKey === field.test ? '测试中…' : '连通测试' }}
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </section>

          <div class="cfg-save-bar">
            <span class="field-hint">修改保存后会立即在当前服务进程中生效，无需重启后端。</span>
            <button type="submit" class="btn btn-primary" :disabled="saving || testing">
              {{ saving ? '正在保存…' : '保存全部配置' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import AppTopbar from '@/components/AppTopbar.vue'
import {
  getRuntimeConfig,
  listPlatformAccounts,
  platformQrUrl,
  saveRuntimeConfig,
  startPlatformLogin,
  testRuntimeConfig
} from '@/api'
import { apiErrorMessage } from '@/api/client'
import { CONFIG_TABS } from '@/utils/constants'
import { toast } from '@/stores/toast'

defineOptions({ name: 'ConfigView' })
defineEmits(['open-menu'])

const activeSection = ref('accounts')
const groups = ref([])
const draft = reactive({})
const revealed = reactive({})
const accounts = ref([])
const qr = ref({})
const qrToken = ref({})
const error = ref('')
const saving = ref(false)
const testingKey = ref('')
const testing = ref(false)
const saved = ref(false)
const connecting = ref('')
const checks = reactive({})
const tabRefs = ref([])

let timer = 0

const visibleGroups = computed(() => {
  if (activeSection.value === 'models') {
    return groups.value.filter((group) => group.group === '模型' || group.group === '配图')
  }
  return groups.value.filter((group) => group.group !== '模型' && group.group !== '配图')
})

function groupDesc(name) {
  return (
    {
      模型: '配置文案与选题规划使用的对话大模型接口与采样参数',
      配图: '配置商品场景图与封面生成使用的生图模型',
      知识库: '配置产品资料语义检索使用的向量模型与匹配阈值',
      公众号: '配置微信公众号官方接口凭证（可选）',
      发布: '控制是否开启自动发布与扫码等待超时',
      运营数据: '配置定时导入创作者后台数据的执行时间'
    }[name] || ''
  )
}

function setTabRef(element, index) {
  if (element) tabRefs.value[index] = element
}

function onTabKey(event, index) {
  const keys = ['ArrowLeft', 'ArrowRight', 'Home', 'End']
  if (!keys.includes(event.key)) return
  event.preventDefault()
  const last = CONFIG_TABS.length - 1
  let next = index
  if (event.key === 'ArrowLeft') next = index === 0 ? last : index - 1
  if (event.key === 'ArrowRight') next = index === last ? 0 : index + 1
  if (event.key === 'Home') next = 0
  if (event.key === 'End') next = last
  activeSection.value = CONFIG_TABS[next].id
  nextTick(() => tabRefs.value[next]?.focus())
}

function fill(nextGroups) {
  groups.value = nextGroups
  for (const group of nextGroups) {
    for (const field of group.fields) {
      draft[field.key] = field.value ?? ''
    }
  }
}

function statusText(account) {
  return (
    {
      disconnected: '未连接',
      waiting_scan: '等待确认',
      connected: '已连接',
      expired: '二维码已过期',
      error: '连接异常'
    }[account.state] || '未连接'
  )
}

function statusBadgeClass(account) {
  if (account.state === 'connected') return 'badge-ok'
  if (account.state === 'waiting_scan') return 'badge-info'
  if (account.state === 'error' || account.state === 'expired') return 'badge-danger'
  return ''
}

async function loadAccounts() {
  const data = await listPlatformAccounts()
  accounts.value = data.accounts || []
  for (const account of accounts.value) {
    const showing = account.platform !== 'douyin' && account.state === 'waiting_scan' && account.has_qr && !account.message.startsWith('已扫码') && !account.message.startsWith('已确认')
    if (showing && qrToken.value[account.platform] !== account.qr_token) {
      try {
        const url = await platformQrUrl(account.platform, account.qr_token)
        const previous = qr.value[account.platform]
        if (previous) URL.revokeObjectURL(previous)
        qr.value = { ...qr.value, [account.platform]: url }
        qrToken.value = { ...qrToken.value, [account.platform]: account.qr_token }
      } catch {
        /* QR is still being generated */
      }
    }
    if (!showing && qr.value[account.platform]) {
      URL.revokeObjectURL(qr.value[account.platform])
      const next = { ...qr.value }
      const stamps = { ...qrToken.value }
      delete next[account.platform]
      delete stamps[account.platform]
      qr.value = next
      qrToken.value = stamps
    }
  }
}

const douyinLoginWindowUrl = '/login-browser'
let douyinLoginWindow = null

async function connect(platform) {
  error.value = ''
  connecting.value = platform
  if (platform === 'douyin') {
    douyinLoginWindow = window.open(
      douyinLoginWindowUrl,
      'douyin-project-login',
      'popup,width=1360,height=980'
    )
  }
  try {
    await startPlatformLogin(platform)
    await loadAccounts()
    if (platform === 'douyin' && douyinLoginWindow && !douyinLoginWindow.closed) {
      douyinLoginWindow.focus()
    }
  } catch (exception) {
    if (platform === 'douyin' && douyinLoginWindow && !douyinLoginWindow.closed) {
      douyinLoginWindow.close()
      douyinLoginWindow = null
    }
    error.value = apiErrorMessage(exception, '未能打开登录页')
  } finally {
    connecting.value = ''
  }
}

async function save() {
  saving.value = true
  saved.value = false
  error.value = ''
  try {
    const data = await saveRuntimeConfig({ ...draft })
    fill(data.groups || [])
    saved.value = true
    toast.success('配置已保存并生效')
  } catch (exception) {
    error.value = apiErrorMessage(exception, '保存失败')
  } finally {
    saving.value = false
  }
}

function checkText(key) {
  const item = checks[key]
  if (!item) return ''
  if (item.ok === true) return item.detail ? `连接通过 · ${item.detail}` : '连接通过'
  if (item.ok === false) return item.detail ? `测试失败 · ${item.detail}` : '测试失败'
  return item.detail ? `未配置 · ${item.detail}` : '未配置'
}

function checkClass(key) {
  const item = checks[key]
  if (!item) return ''
  if (item.ok === true) return 'is-ok'
  if (item.ok === false) return 'is-bad'
  return 'is-skip'
}

async function testOne(key) {
  testingKey.value = key
  testing.value = true
  error.value = ''
  try {
    const data = await saveRuntimeConfig({ ...draft })
    fill(data.groups || [])
    saved.value = true
    const result = await testRuntimeConfig(key)
    for (const item of result.checks || []) {
      checks[item.key || key] = item
    }
  } catch (exception) {
    error.value = apiErrorMessage(exception, '连通性测试未能完成')
  } finally {
    testingKey.value = ''
    testing.value = false
  }
}

function stopPolling() {
  if (timer) {
    window.clearInterval(timer)
    timer = 0
  }
}

function startPolling() {
  stopPolling()
  timer = window.setInterval(() => {
    if (activeSection.value !== 'accounts') return
    loadAccounts().catch(() => {})
    if (accounts.value.some((account) => account.platform === 'douyin' && account.state === 'connected')) {
      if (douyinLoginWindow && !douyinLoginWindow.closed) douyinLoginWindow.close()
      douyinLoginWindow = null
    }
  }, 1000)
}

watch(activeSection, (section) => {
  if (section === 'accounts') loadAccounts().catch(() => {})
})

onMounted(async () => {
  try {
    const data = await getRuntimeConfig()
    fill(data.groups || [])
    await loadAccounts()
  } catch (exception) {
    error.value = apiErrorMessage(exception, '配置加载失败')
  }
  startPolling()
})

onBeforeUnmount(() => {
  stopPolling()
  Object.values(qr.value).forEach((url) => URL.revokeObjectURL(url))
})
</script>

<style scoped>
.cfg-error {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-radius: var(--r-md);
  background: var(--danger-soft);
  border: 1px solid var(--danger-border);
  color: var(--danger);
  font-size: var(--text-sm);
}

.account-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}

.account-card {
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.account-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  min-width: 0;
}

.account-title {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
}

.account-title h3 {
  flex: none;
  font-size: var(--text-md);
  font-weight: 650;
  line-height: 1.4;
  white-space: nowrap;
}

.account-head > .badge {
  flex: none;
  max-width: min(52%, 260px);
}

.account-error {
  width: 100%;
  min-width: 0;
  box-sizing: border-box;
  display: grid;
  grid-template-columns: 16px minmax(0, 1fr);
  align-items: start;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid var(--danger-border);
  border-radius: var(--r-sm);
  background: var(--danger-soft);
  color: var(--danger);
  font-size: var(--text-xs);
  line-height: 1.55;
}

.account-error svg {
  margin-top: 1px;
}

.account-error span {
  min-width: 0;
  overflow-wrap: anywhere;
}

.account-qr-box {
  width: 100%;
  min-width: 0;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 12px;
  border: 1px dashed var(--border-strong);
  border-radius: var(--r-md);
}

.account-qr-box.is-loading .field-hint {
  width: 100%;
  max-width: 100%;
  box-sizing: border-box;
  text-align: left;
  overflow-wrap: anywhere;
}

.account-qr-box img {
  width: 200px;
  height: 200px;
  background: #fff;
  border-radius: 8px;
  object-fit: contain;
  /* 二维码是密集黑白方块，缩放时一旦做平滑插值就糊了，手机扫不出来 */
  image-rendering: pixelated;
}

.account-qr-box.is-loading {
  min-height: 234px;
  justify-content: center;
}

.qr-skeleton {
  width: 200px;
  height: 200px;
  border-radius: 8px;
  background: linear-gradient(100deg, #f1f2f4 20%, #fafbfc 40%, #f1f2f4 60%);
  background-size: 220% 100%;
  animation: qr-sweep 1.3s ease-in-out infinite;
}

@keyframes qr-sweep {
  from {
    background-position: 120% 0;
  }
  to {
    background-position: -20% 0;
  }
}

.account-foot {
  margin-top: auto;
  padding-top: 4px;
}

.cfg-fields {
  display: flex;
  flex-direction: column;
}

.cfg-row {
  display: grid;
  grid-template-columns: minmax(200px, 300px) minmax(0, 1fr);
  gap: 12px 24px;
  align-items: start;
  padding: 16px 20px;
  border-bottom: 1px solid var(--border-subtle);
}

.cfg-row:last-child {
  border-bottom: 0;
}

.cfg-row.is-switch {
  align-items: center;
}

.cfg-row-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.cfg-row-control {
  min-width: 0;
}

.cfg-input-group {
  display: flex;
  align-items: center;
  gap: 8px;
}

.cfg-input-wrap {
  position: relative;
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
}

.has-eye {
  padding-right: 38px;
}

.eye-btn {
  position: absolute;
  right: 3px;
  width: 32px;
  height: 32px;
}

.check-pill {
  margin-top: 2px;
  font-size: var(--text-xs);
  font-weight: 600;
}

.check-pill.is-ok {
  color: var(--ok);
}

.check-pill.is-bad {
  color: var(--danger);
}

.check-pill.is-skip {
  color: var(--ink-3);
}

.cfg-save-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 20px;
  border-radius: var(--r-lg);
  background: var(--bg-surface);
  border: 1px solid var(--border);
}

.connect-help {
  padding-bottom: 6px;
}

.help-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0;
  padding: 4px 20px 16px;
}

.help-item {
  padding: 12px 20px 12px 0;
  border-right: 1px solid var(--border-subtle);
}

.help-item:last-child {
  border-right: 0;
  padding-right: 0;
}

.help-item:not(:first-child) {
  padding-left: 20px;
}

.help-no {
  display: inline-block;
  margin-bottom: 6px;
  font-size: var(--text-2xs);
  font-weight: 700;
  color: var(--accent-strong);
}

.help-item strong {
  display: block;
  font-size: var(--text-sm);
  font-weight: 650;
}

.help-item p {
  margin-top: 4px;
  font-size: var(--text-xs);
  line-height: 1.6;
  color: var(--ink-3);
}

.help-note {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 20px 16px;
  padding: 10px 12px;
  border-radius: var(--r-sm);
  background: var(--bg-subtle);
  font-size: var(--text-xs);
  line-height: 1.6;
  color: var(--ink-3);
}

.help-note svg {
  flex: none;
  margin-top: 2px;
}

@media (max-width: 960px) {
  .account-grid {
    grid-template-columns: 1fr;
  }

  .cfg-row {
    grid-template-columns: 1fr;
    gap: 8px;
  }

  .cfg-save-bar {
    flex-direction: column;
    align-items: stretch;
  }

  .help-grid {
    grid-template-columns: 1fr;
  }

  .help-item,
  .help-item:not(:first-child) {
    padding: 12px 0;
    border-right: 0;
    border-bottom: 1px solid var(--border-subtle);
  }

  .help-item:last-child {
    border-bottom: 0;
  }
}
</style>
