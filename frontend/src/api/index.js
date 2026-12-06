import { api, getToken, removeToken, rootApi } from './client'
import { handleSSEStream } from './sse'

/* ------------------------------- Auth ---------------------------------- */

export async function register(username, password) {
  const res = await api.post('/auth/register', { username, password })
  return res.data
}

export async function login(username, password) {
  const res = await api.post('/auth/login', { username, password })
  return res.data
}

export async function getCurrentUser() {
  const res = await api.get('/auth/me')
  return res.data
}

/* ------------------------------ Workflow -------------------------------- */

export async function startWorkflow(topicDirection) {
  const payload =
    typeof topicDirection === 'string'
      ? { topic_direction: topicDirection, content_style: 'xiaohongshu' }
      : {
          product_name: topicDirection.productName || topicDirection.topic_direction || '',
          product_id: topicDirection.productId || '',
          source_id: topicDirection.sourceId || '',
          topic_direction: topicDirection.productName || topicDirection.topic_direction || '',
          content_style: topicDirection.contentStyle || 'xiaohongshu'
        }
  const res = await api.post('/workflow/start', payload)
  return res.data
}

export async function getWorkflowState(threadId) {
  const res = await api.get(`/workflow/state/${threadId}`)
  return res.data
}

export async function selectTopic(threadId, selectedTopic) {
  const res = await api.post(`/workflow/resume/${threadId}`, {
    action: 'select_topic',
    data: { selected_topic: selectedTopic }
  })
  return res.data
}

export async function approveArticle(threadId) {
  const res = await api.post(`/workflow/resume/${threadId}`, { action: 'approve' })
  return res.data
}

export async function rejectArticle(threadId, feedback) {
  const res = await api.post(`/workflow/resume/${threadId}`, {
    action: 'reject',
    data: { feedback }
  })
  return res.data
}

export async function reviseImage(threadId, index, feedback) {
  const res = await api.post(`/workflow/resume/${threadId}`, {
    action: 'revise_image',
    data: { index, feedback }
  })
  return res.data
}

export async function getWorkflowHistory(threadId) {
  const res = await api.get(`/workflow/history/${threadId}`)
  return res.data
}

export async function getAllThreads() {
  const res = await api.get('/workflow/threads')
  return res.data
}

export async function deleteThread(threadId) {
  const res = await api.delete(`/workflow/threads/${threadId}`)
  return res.data
}

export async function republishThread(threadId, confirmedNotPublished = false) {
  const res = await api.post(
    `/workflow/publish/${threadId}`,
    { confirmed_not_published: confirmedNotPublished },
    { timeout: 360000 }
  )
  return res.data
}

/* ------------------------------ Knowledge -------------------------------- */

export async function searchKnowledge(query) {
  const res = await api.get('/knowledge/items', { params: { q: query, limit: 10 } })
  return res.data
}

export async function listKnowledge(params) {
  const res = await api.get('/knowledge/items', { params })
  return res.data
}

export async function createKnowledgeItem(payload) {
  const res = await api.post('/knowledge/items', payload)
  return res.data
}

export async function deleteKnowledgeItem(sourceId) {
  const res = await api.delete(`/knowledge/items/${sourceId}`)
  return res.data
}

export async function getKnowledgeItem(sourceId) {
  const res = await api.get(`/knowledge/items/${sourceId}`)
  return res.data
}

/* ------------------------------- Assets ---------------------------------- */

export async function listAssets(params) {
  const res = await api.get('/assets', { params })
  return res.data
}

export async function uploadAsset(file, { product_id = '', product_name = '', role = 'product' } = {}) {
  const form = new FormData()
  form.append('file', file)
  form.append('product_id', product_id)
  form.append('product_name', product_name)
  form.append('role', role)
  const res = await api.post('/assets/upload', form, { timeout: 180000 })
  return res.data
}

export async function deleteAsset(assetId) {
  const res = await api.delete(`/assets/${assetId}`)
  return res.data
}

/* -------------------------------- Metrics -------------------------------- */

export async function getThreadMetrics(threadId) {
  const res = await api.get(`/metrics/${threadId}`)
  return res.data
}

export async function importPlatformMetrics() {
  const res = await api.post('/metrics/import', {}, { timeout: 120000 })
  return res.data
}

/* --------------------------------- Ops ----------------------------------- */

export async function opsOverview() {
  const res = await api.get('/ops/overview')
  return res.data
}

export async function opsContents(days = 30) {
  const res = await api.get('/ops/contents', { params: { days } })
  return res.data
}

export async function opsReview(days = 7) {
  const res = await api.get('/ops/review', { params: { days } })
  return res.data
}

export async function refreshOps() {
  const res = await api.post('/ops/refresh', {}, { timeout: 360000 })
  return res.data
}

export async function syncOpsAsync() {
  const res = await api.post('/ops/sync')
  return res.data
}

export async function getPlatformFeed(pid) {
  const res = await rootApi.get(`/${pid}/data`)
  return res.data
}

export async function getPlatformConnState(pid) {
  const res = await rootApi.get(`/${pid}/state`)
  return res.data
}

export async function connectPlatformAccount(pid) {
  const res = await rootApi.post(`/${pid}/connect`)
  return res.data
}

export async function disconnectPlatformAccount(pid) {
  const res = await rootApi.post(`/${pid}/disconnect`)
  return res.data
}

export async function listProductCovers() {
  const res = await rootApi.get('/product-covers')
  return res.data
}

export async function updateContentCover(platform, title, assetId = '') {
  const res = await rootApi.post('/content/cover', {
    platform,
    title,
    asset_id: assetId || ''
  })
  return res.data
}

export async function triggerOpsRefresh() {
  const res = await rootApi.post('/refresh')
  return res.data
}

export async function getOpsRefreshStatus() {
  const res = await rootApi.get('/refresh/status')
  return res.data
}

/* -------------------------------- Accounts -------------------------------- */

export async function listPlatformAccounts() {
  const res = await api.get('/accounts')
  return res.data
}

export async function startPlatformLogin(platform) {
  const res = await api.post(`/accounts/${platform}/login`)
  return res.data
}

export async function createDouyinLoginBrowserTicket() {
  const res = await api.post('/accounts/douyin/login-browser-ticket')
  return res.data.ticket
}

export async function createDouyinPublishBrowserTicket() {
  const res = await api.post('/accounts/douyin/publish-browser-ticket')
  return res.data.ticket
}

export async function platformQrUrl(platform, version = '') {
  const res = await api.get(`/accounts/${platform}/qr`, {
    responseType: 'blob',
    params: version ? { v: version } : undefined
  })
  return URL.createObjectURL(res.data)
}

/* --------------------------------- Config -------------------------------- */

export async function saveRuntimeConfig(values) {
  const res = await api.put('/config', { values })
  return res.data
}

export async function testRuntimeConfig(target = '') {
  const res = await api.post('/config/test', {}, {
    params: target ? { target } : {},
    timeout: 180000
  })
  return res.data
}

export async function getRuntimeConfig() {
  const res = await api.get('/config')
  return res.data
}

/* ------------------------------ Streaming -------------------------------- */

/** Read candidate titles as they arrive; done means the workflow can resume. */
export async function streamStartWorkflow(topicDirection, callbacks) {
  const payload =
    typeof topicDirection === 'string'
      ? { product_name: topicDirection, topic_direction: topicDirection }
      : {
          product_name: topicDirection.productName || topicDirection.topic_direction || '',
          product_id: topicDirection.productId || '',
          source_id: topicDirection.sourceId || '',
          topic_direction: topicDirection.productName || topicDirection.topic_direction || '',
          content_style: topicDirection.contentStyle || 'xiaohongshu'
        }
  const ended = await postWorkflowStream('start', payload, callbacks)
  if (!ended) throw new Error('选题连接提前断开，请重试')
}

export function resumeView(data) {
  return {
    status: data.status,
    is_completed: data.is_completed,
    interrupt_info: data.interrupt_info,
    message: data.message,
    values: {
      article_content: data.result?.article_content || '',
      visual_points: data.result?.visual_points || [],
      image_urls: data.result?.image_urls || [],
      post_images: data.result?.post_images || [],
      warnings: data.result?.warnings || [],
      product_context: data.result?.product_context || [],
      article_meta: data.result?.article_meta || {},
      publish_status: data.result?.publish_status || '',
      publish_error: data.result?.publish_error || '',
      publish_channel: data.result?.publish_channel || '',
      publish_result: data.result?.publish_result || {},
      node_metrics: data.node_metrics
    }
  }
}

export async function streamApproveArticle(threadId, callbacks) {
  try {
    callbacks.onResume?.({ thread_id: threadId, action: 'approve' })
    callbacks.onStart?.({ stream_mode: 'updates' })

    const res = await api.post(`/workflow/resume/${threadId}`, { action: 'approve' }, {
      timeout: 360000
    })
    const data = res.data

    if (data.result?.visual_points) {
      callbacks.onUpdate?.('extract_visuals', {
        visual_points: data.result.visual_points,
        node_metrics: data.node_metrics
      })
    }
    if (data.result?.image_urls) {
      callbacks.onUpdate?.('generate_images', {
        image_urls: data.result.image_urls,
        node_metrics: data.node_metrics
      })
    }
    callbacks.onDone?.(resumeView(data))
  } catch (error) {
    callbacks.onError?.(error.response?.data?.detail || error.message)
  }
}

export function streamSelectTopic(threadId, selectedTopic, callbacks) {
  return postStream(threadId, {
    action: 'select_topic',
    data: { selected_topic: selectedTopic }
  }, callbacks)
}

export function streamRejectArticle(threadId, feedback, callbacks) {
  return postStream(threadId, {
    action: 'reject',
    data: { feedback: feedback || '' }
  }, callbacks)
}

function postStream(threadId, body, callbacks) {
  return postWorkflowStream(`resume/${threadId}`, body, callbacks)
}

async function postWorkflowStream(path, body, callbacks) {
  const token = getToken()
  const base = import.meta.env.VITE_API_BASE || '/api/v1'
  const response = await fetch(`${base}/workflow/stream/${path}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {})
    },
    body: JSON.stringify(body)
  })
  if (response.status === 401) {
    removeToken()
    window.dispatchEvent(new CustomEvent('auth:logout'))
    throw new Error('登录状态已失效，请重新登录')
  }
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    throw new Error(typeof error?.detail === 'string' ? error.detail : `请求失败（${response.status}）`)
  }
  return handleSSEStream(response, callbacks)
}
