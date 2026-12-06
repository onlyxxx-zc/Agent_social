<template>
  <main class="login-desktop">
    <header class="login-toolbar">
      <strong>{{ publishing ? '抖音发布验证' : '抖音独立登录窗口' }}</strong>
      <span class="login-state" :class="{ 'is-error': failed }" role="status" aria-live="polite">{{ state }}</span>
      <button v-if="failed" type="button" class="retry-button" @click="connect">重试连接</button>
      <button type="button" class="close-button" @click="closeWindow">关闭窗口</button>
    </header>
    <section ref="screen" class="remote-screen" aria-label="抖音创作者中心浏览器"></section>
    <p v-if="failed" class="login-error">{{ failureHint }}</p>
    <p v-else class="login-hint">
      {{ publishing ? '请直接在下方抖音页面获取并输入短信验证码。验证后回到运营助手查看结果。' : '在此窗口扫码并完成抖音要求的验证；登录成功后会自动保存到项目。' }}
    </p>
  </main>
</template>

<script setup>
import RFB from '@novnc/novnc'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { createDouyinLoginBrowserTicket, createDouyinPublishBrowserTicket } from '@/api'
import { apiErrorMessage } from '@/api/client'

const publishing = new URLSearchParams(window.location.search).get('mode') === 'publish'
const screen = ref(null)
const state = ref('正在连接独立浏览器…')
const failed = ref(false)
const failureHint = ref('')
let rfb = null

async function connect() {
  failed.value = false
  state.value = '正在连接独立浏览器…'
  if (rfb) {
    rfb.disconnect()
    rfb = null
  }
  try {
    const ticket = await (publishing ? createDouyinPublishBrowserTicket() : createDouyinLoginBrowserTicket())
    const scheme = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const socketPath = publishing ? 'publish-ws' : 'login-ws'
    const socketUrl = `${scheme}//${window.location.host}/${socketPath}/?ticket=${encodeURIComponent(ticket)}`
    rfb = new RFB(screen.value, socketUrl)
    rfb.scaleViewport = true
    rfb.resizeSession = false
    rfb.showDotCursor = true
    rfb.addEventListener('connect', () => {
      failed.value = false
      state.value = publishing ? '已连接：请在下方抖音页面完成短信验证' : '已连接：请在下方窗口扫码登录'
    })
    rfb.addEventListener('disconnect', (event) => {
      if (event.detail?.clean) {
        state.value = publishing ? '验证窗口已关闭，请查看发布结果' : '登录浏览器已关闭'
        return
      }
      failed.value = true
      state.value = '独立浏览器连接中断'
      failureHint.value = publishing ? '请回运营助手查看发布状态。' : '登录浏览器暂时没连上，点“重试连接”即可。'
    })
    rfb.addEventListener('credentialsrequired', () => {
      failed.value = true
      state.value = '登录浏览器需要认证信息'
      failureHint.value = '请重新打开浏览器窗口。'
    })
  } catch (error) {
    failed.value = true
    state.value = '独立浏览器连接失败'
    failureHint.value = apiErrorMessage(error, '浏览器暂时没连上，请重试连接。')
  }
}

function closeWindow() {
  window.close()
}

onMounted(connect)
onBeforeUnmount(() => rfb?.disconnect())
</script>

<style scoped>
.login-desktop {
  width: 100vw;
  height: 100vh;
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  background: #14171c;
  color: #f7f8fa;
  overflow: hidden;
}

.login-toolbar {
  min-height: 54px;
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 0 18px;
  background: #20242b;
  border-bottom: 1px solid #353b45;
  font-size: 14px;
}

.login-state {
  flex: 1;
  color: #b9c0ca;
}

.login-state.is-error {
  color: #ffb0a8;
}

.close-button,
.retry-button {
  border: 1px solid #555e6b;
  border-radius: 8px;
  padding: 7px 12px;
  background: #303641;
  color: #fff;
  cursor: pointer;
}

.retry-button {
  border-color: #bd5144;
  background: #bd5144;
}

.remote-screen {
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}

.remote-screen :deep(canvas) {
  display: block;
}

.login-hint,
.login-error {
  margin: 0;
  padding: 10px 16px;
  background: #20242b;
  color: #c9cfd8;
  font-size: 13px;
}

.login-error {
  color: #ffb0a8;
}
</style>
