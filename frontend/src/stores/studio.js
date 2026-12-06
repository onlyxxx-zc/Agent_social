import { computed, nextTick, reactive } from 'vue'
import {
  getThreadMetrics,
  getWorkflowState,
  importPlatformMetrics,
  platformQrUrl,
  republishThread,
  resumeView,
  reviseImage,
  searchKnowledge,
  streamApproveArticle,
  streamRejectArticle,
  streamSelectTopic,
  streamStartWorkflow
} from '@/api'
import { apiErrorMessage } from '@/api/client'
import {
  DONE_LABELS,
  NODE_NAMES,
  PREVIEW_KICKERS,
  STYLE_STEPS,
  normalizeStyle,
  styleLabel
} from '@/utils/constants'
import { escapeHtml, formatDuration, formatWhen } from '@/utils/format'
import { renderMarkdown } from '@/utils/markdown'
import { askConfirm } from './confirm'
import { toast } from './toast'
import { threads } from './threads'

/* --------------------------- Race-condition guards ------------------------- */
let viewSeq = 0
const inflightThreads = new Map()
const settledThreads = new Map()
const articleBuffers = new Map()
let suggestTimer = 0
let publishTimer = 0
const activePublishStatuses = ['publishing', 'awaiting_scan', 'verifying']

const emptyState = () => ({
  currentStep: 0,
  loading: false,
  exporting: false,
  threadId: '',
  workflowStatus: '',
  interruptInfo: null,
  topicDirection: '',
  contentStyle: 'xiaohongshu',
  articleMeta: {},
  productId: '',
  sourceId: '',
  productSuggestions: [],
  productContext: [],
  workflowWarnings: [],
  postImages: [],
  imageNotes: {},
  revisingIndex: null,
  hiddenMissing: {},
  openingThreadId: '',
  generatedTopics: [],
  selectedTopic: '',
  topicFirstPaintMs: null,
  topicsReadyMs: null,
  articleContent: '',
  feedback: '',
  imageUrls: [],
  nodeMetrics: [],
  publishStatus: '',
  publishError: '',
  publishDetail: '',
  publishNeedsVerification: false,
  publishChannel: '',
  publishQr: '',
  postMetric: null,
  metricDelta: null,
  importingMetrics: false,
  streamLogs: []
})

export const studio = reactive({
  ...emptyState(),

  /* ------------------------------- Computed ------------------------------- */
  activeStyle: computed(() => normalizeStyle(studio.contentStyle)),
  styleLabelText: computed(() => styleLabel(studio.contentStyle)),
  pageMeta: computed(() => {
    const steps = STYLE_STEPS[studio.activeStyle]
    return steps[studio.currentStep] || steps[0]
  }),
  previewKicker: computed(() => PREVIEW_KICKERS[studio.activeStyle]),
  postTitle: computed(() => (studio.selectedTopic || '').trim() || '未命名'),
  articleHtml: computed(() => renderMarkdown(studio.articleContent)),
  visiblePostImages: computed(() =>
    studio.postImages
      .map((image, index) => ({ ...image, index }))
      .filter((image) => !(image.source === 'missing' && studio.hiddenMissing[image.index]))
  ),
  totalDuration: computed(() =>
    formatDuration(studio.nodeMetrics.reduce((sum, item) => sum + (item.duration_ms || 0), 0))
  ),
  totalTokens: computed(() =>
    studio.nodeMetrics.reduce((sum, item) => sum + (item.total_tokens || 0), 0)
  ),
  tokenCount: computed(() => studio.streamLogs.filter((log) => log.type === 'llm_token').length),
  updateCount: computed(() => studio.streamLogs.filter((log) => log.type === 'update').length),
  needsDouyinRetryConfirmation: computed(
    () => studio.activeStyle === 'douyin' && studio.publishStatus === 'unknown'
  ),
  canRepublish: computed(
    () =>
      studio.currentStep === 4 &&
      (studio.needsDouyinRetryConfirmation ||
        !['published', 'awaiting_scan', 'verifying', 'unknown'].includes(studio.publishStatus))
  ),
  republishLabel: computed(() => {
    if (studio.needsDouyinRetryConfirmation) return '核对后重新发布'
    if (studio.publishStatus === 'running') return '正在提交…'
    if (!studio.publishStatus || studio.workflowStatus === 'publishing') return '发布到平台'
    return '重新发布'
  }),
  publishBadgeLabel: computed(() => {
    if (studio.publishNeedsVerification) return '等待短信验证'
    if (studio.publishStatus === 'unknown') return '结果待核对'
    if (studio.publishStatus === 'running') return '正在提交'
    if (studio.publishStatus === 'published' && studio.activeStyle === 'douyin') return '已提交'
    return studio.statusLabel(studio.publishStatus || studio.workflowStatus)
  }),
  publishSummary: computed(() => {
    const platform = styleLabel(studio.activeStyle)
    if (studio.publishNeedsVerification) {
      return '抖音要求本人验证。请打开验证窗口，在抖音页面获取并输入短信验证码，完成后返回这里查看发布结果。'
    }
    if (studio.publishStatus === 'published') {
      if (studio.activeStyle === 'wechat' && studio.publishChannel === 'browser') {
        return studio.publishDetail || '微信公众平台已确认发表。'
      }
      if (studio.activeStyle === 'douyin') return '抖音已确认提交，审核和公开状态以作品管理为准。'
      return studio.publishChannel === 'wechat_api'
        ? '已通过微信公众号官方接口提交发表。'
        : `已从本机浏览器会话提交到${platform}。`
    }
    if (studio.publishStatus === 'awaiting_scan') return '草稿已填好，管理员扫码后才会公开发表。'
    if (studio.publishStatus === 'verifying') return '系统正在自动核对公众号发表记录，确认后会更新这里和历史记录。'
    if (studio.publishStatus === 'unknown') {
      if (studio.activeStyle === 'wechat' && studio.publishDetail) return studio.publishDetail
      if (studio.needsDouyinRetryConfirmation) {
        return '抖音未确认上次提交。请用发布时的账号查找同名作品，也要查看审核中；确认没有这条作品后可重发。'
      }
      return '平台未返回明确确认，请先到创作者后台按标题核对，避免重复发布。'
    }
    if (studio.publishStatus === 'publishing') return '正在后台执行发布流程，可以留在当前页查看结果。'
    if (studio.publishStatus === 'running') return '正在打开发布页，请稍候…'
    if (studio.publishStatus === 'failed') return '本次提交未成功，检查账号连接后可点击重新发布。'
    if (studio.publishStatus === 'skipped') return '自动发布未开启，请在「系统配置」打开允许发布后再试。'
    if (studio.workflowStatus === 'publishing') return '上次发布意外中断，可重新提交发布。'
    return `内容尚未发布到${platform}。`
  }),

  /* ------------------------------- Helpers -------------------------------- */
  isViewing(id) {
    return Boolean(id) && studio.threadId === id
  },

  isStepDone(index) {
    return studio.currentStep > index || studio.currentStep === 4
  },

  statusLabel(status) {
    return (
      {
        initialized: '未开始',
        started: '正在生成选题',
        topics_generated: '待选择选题',
        topic_selected: '正在写文案',
        draft_generated: '待审核文案',
        review_approved: '正在生成配图',
        images_pending_review: '待审核配图',
        images_revising: '正在重画配图',
        review_rejected: '正在重写',
        visuals_extracted: '正在生成配图',
        publishing: '正在发布',
        published: '已发布',
        awaiting_scan: '等待扫码',
        verifying: '正在核对',
        publish_verifying: '正在核对',
        failed: '发布失败',
        publish_failed: '发布失败',
        publish_unknown: '请核对后台',
        completed: '已完成',
        error: '出错',
        unknown: '进行中'
      }[status] || '进行中'
    )
  },

  threadPillLabel(thread) {
    if (!thread.is_completed) return studio.statusLabel(thread.status)
    if (['publishing', 'published', 'awaiting_scan', 'publish_verifying', 'publish_failed', 'publish_unknown'].includes(thread.status)) {
      return studio.statusLabel(thread.status)
    }
    return '已完成'
  },

  threadPillClass(thread) {
    if (!thread.is_completed) return 'is-live'
    if (['awaiting_scan', 'publish_verifying', 'publish_failed', 'publish_unknown', 'publishing'].includes(thread.status)) {
      return 'is-live'
    }
    return 'is-done'
  },

  nodeName(nodeName) {
    return NODE_NAMES[nodeName] || nodeName
  },

  addStreamLog(type, data, source = '') {
    const log = {
      id: `${Date.now()}-${Math.random().toString(16).slice(2, 8)}`,
      time: new Date().toLocaleTimeString('zh-CN', { hour12: false }),
      type,
      source,
      message: studio.getLogMessage(type, data)
    }
    studio.streamLogs.push(log)
    if (studio.streamLogs.length > 200) studio.streamLogs.splice(0, studio.streamLogs.length - 200)
  },

  getLogMessage(type, data) {
    if (type === 'llm_token') return data
    if (type === 'init') return `线程 ${data.thread_id || ''} 已创建`
    if (type === 'start') return `开始执行 · 模式 ${data.stream_mode || 'updates'}`
    if (type === 'node_start') return `进入节点 ${studio.nodeName(data.node)}`
    if (type === 'node_end') return `完成节点 ${studio.nodeName(data.node)}`
    if (type === 'llm_start') return `模型开始生成 ${data?.node ? studio.nodeName(data.node) : ''}`
    if (type === 'llm_end') return `生成结束 · ${data?.total_tokens || 0} tokens`
    if (type === 'update') return `节点更新 ${studio.nodeName(data.node)}`
    if (type === 'done') return `执行完成 · ${data?.status || 'ok'}`
    if (type === 'error') return `执行出错 · ${data?.message || ''}`
    return typeof data === 'string' ? data : JSON.stringify(data)
  },

  clearStreamLogs() {
    studio.streamLogs = []
  },

  rememberInflight(id, action) {
    if (!id) return
    inflightThreads.set(id, action)
    settledThreads.delete(id)
  },

  rememberSettled(id, action, data) {
    if (!id) return
    inflightThreads.delete(id)
    settledThreads.set(id, { action, data })
    articleBuffers.delete(id)
  },

  forgetThreadJob(id) {
    inflightThreads.delete(id)
    articleBuffers.delete(id)
  },

  appendArticleToken(id, content) {
    const next = (articleBuffers.get(id) || '') + content
    articleBuffers.set(id, next)
    if (studio.isViewing(id)) studio.articleContent = next
  },

  /* ------------------------------ Reset ----------------------------------- */
  reset() {
    viewSeq += 1
    stopPublishPoll()
    Object.assign(studio, emptyState())
  },

  /* --------------------------- Publish polling ---------------------------- */
  rememberPublish(values) {
    studio.publishStatus = values?.publish_status || ''
    studio.publishError = values?.publish_error || ''
    studio.publishDetail = values?.publish_result?.detail || ''
    studio.publishNeedsVerification = values?.publish_needs_verification === true
    studio.publishChannel = values?.publish_channel || ''
  },

  async loadPublishQr() {
    if (studio.publishStatus !== 'awaiting_scan') {
      studio.publishQr = ''
      return
    }
    try {
      studio.publishQr = await platformQrUrl(studio.activeStyle)
    } catch {
      studio.publishQr = ''
    }
  },

  watchPublish(id) {
    stopPublishPoll()
    if (!id || !activePublishStatuses.includes(studio.publishStatus)) return
    publishTimer = window.setInterval(() => {
      refreshPublish(id).catch(() => {})
    }, 2000)
  },

  /* ------------------------------ Load thread ----------------------------- */
  determineCurrentStep(state) {
    const values = state.values || {}
    const info = state.interrupt_info
    const next = state.next_nodes || []
    if (state.is_completed || next.includes('publish') || values.status === 'publishing') return 4
    if (info?.action_required === 'select_topic') return 1
    if (info?.action_required === 'review') return 2
    if (info?.action_required === 'review_images') return 3
    if (
      next.some((node) =>
        ['extract_visuals', 'generate_images', 'match_assets', 'compose_images', 'regenerate_image', 'human_image_review'].includes(node)
      )
    ) {
      return 3
    }
    if (next.some((node) => node === 'write_draft' || node === 'human_review')) return 2
    if (values.image_urls && values.image_urls.length > 0) return 4
    if (values.article_content || values.selected_topic) return 2
    if ((values.generated_topics && values.generated_topics.length > 0) || next.includes('topic_selection')) {
      return 1
    }
    return 0
  },

  async openThread(targetThreadId) {
    if (targetThreadId === studio.threadId) return
    stopPublishPoll()
    const seq = ++viewSeq
    studio.openingThreadId = targetThreadId
    studio.loading = true

    try {
      const state = await getWorkflowState(targetThreadId)
      if (seq !== viewSeq) return

      studio.threadId = targetThreadId
      studio.workflowStatus = state.status
      studio.interruptInfo = state.interrupt_info

      const values = state.values || {}
      studio.topicDirection = values.product_name || values.topic_direction || ''
      studio.contentStyle = normalizeStyle(values.content_style)
      studio.articleMeta = values.article_meta || {}
      studio.productId = values.product_id || ''
      studio.sourceId = values.source_id || ''
      studio.productContext = values.product_context || []
      studio.workflowWarnings = values.warnings || []
      studio.postImages = values.post_images || []
      studio.revisingIndex = null
      studio.generatedTopics = values.generated_topics || []
      if (
        studio.generatedTopics.length === 0 &&
        state.interrupt_info?.action_required === 'select_topic' &&
        Array.isArray(state.interrupt_info.options)
      ) {
        studio.generatedTopics = state.interrupt_info.options
      }
      studio.selectedTopic = values.selected_topic || ''
      studio.articleContent = values.article_content || ''
      studio.imageUrls = values.image_urls || []
      studio.topicFirstPaintMs = null
      studio.topicsReadyMs = null
      studio.rememberPublish(values)
      studio.watchPublish(targetThreadId)
      studio.feedback = ''
      studio.streamLogs = []

      const rawMetrics = state.node_metrics || values.node_metrics || []
      studio.nodeMetrics = rawMetrics.map((item) => ({
        node_name: item.node_name || '',
        duration_ms: item.duration_ms || 0,
        input_tokens: item.input_tokens || 0,
        output_tokens: item.output_tokens || 0,
        total_tokens: item.total_tokens || 0,
        start_time: item.start_time || '',
        end_time: item.end_time || '',
        model: item.model || ''
      }))

      studio.currentStep = studio.determineCurrentStep(state)
      if (seq !== viewSeq) return
      if (studio.currentStep === 4) {
        studio.loadPostMetrics(targetThreadId)
        studio.loadPublishQr()
      } else {
        studio.postMetric = null
        studio.metricDelta = null
      }

      const settled = settledThreads.get(targetThreadId)
      if (settled && settledIsAhead(state, settled)) {
        studio.applySettled(settled)
        return
      }
      const pending = inflightThreads.get(targetThreadId)
      if (pending) {
        studio.applyInflightView(targetThreadId, pending)
        toast.info('该任务仍在执行，完成后将自动推进')
        return
      }
      studio.loading = false
    } catch (error) {
      if (seq !== viewSeq) return
      studio.loading = false
      if (!studio.threadId) {
        studio.currentStep = 0
        studio.interruptInfo = null
        studio.workflowStatus = ''
      }
      toast.error(apiErrorMessage(error, '切换失败'))
    } finally {
      if (seq === viewSeq) studio.openingThreadId = ''
    }
  },

  /* ----------------------------- Result apply ----------------------------- */
  applyReviewResult(data, messageText, messageKind) {
    studio.workflowStatus = data.status || studio.workflowStatus
    studio.interruptInfo = data.interrupt_info ?? studio.interruptInfo
    if (data.values?.article_content) studio.articleContent = data.values.article_content
    if (data.values?.article_meta) studio.articleMeta = data.values.article_meta
    if (data.values?.node_metrics) studio.nodeMetrics = data.values.node_metrics
    studio.currentStep = 2
    studio.loading = false
    if (messageText) toast[messageKind === 'error' ? 'error' : messageKind === 'info' ? 'info' : 'success'](messageText)
  },

  applyImageReview(data, messageText) {
    studio.workflowStatus = data.status || 'images_pending_review'
    studio.interruptInfo = data.interrupt_info ?? studio.interruptInfo
    const values = data.values || {}
    if (values.post_images?.length) studio.postImages = values.post_images
    if (values.image_urls?.length) studio.imageUrls = values.image_urls
    if (values.warnings) studio.workflowWarnings = values.warnings
    if (values.article_content) studio.articleContent = values.article_content
    if (values.node_metrics) studio.nodeMetrics = values.node_metrics
    studio.revisingIndex = null
    studio.currentStep = 3
    studio.loading = false
    if (messageText) toast.success(messageText)
  },

  resumePayload(data) {
    return {
      status: data.status,
      is_completed: data.is_completed,
      interrupt_info: data.interrupt_info,
      values: {
        article_content: data.result?.article_content || studio.articleContent,
        article_meta: data.result?.article_meta || studio.articleMeta,
        content_style: studio.contentStyle,
        image_urls: data.result?.image_urls || [],
        post_images: data.result?.post_images || [],
        warnings: data.result?.warnings || [],
        node_metrics: data.node_metrics
      }
    }
  },

  applyApproveResult(data, reviewMessage) {
    studio.workflowStatus = data.status || studio.workflowStatus
    studio.interruptInfo = data.interrupt_info ?? null
    if (data.values?.image_urls) studio.imageUrls = data.values.image_urls
    if (data.values?.post_images) studio.postImages = data.values.post_images
    if (data.values?.warnings) studio.workflowWarnings = data.values.warnings

    if (!data.is_completed && data.interrupt_info?.action_required === 'review_images') {
      studio.applyImageReview(data, reviewMessage || '配图已生成，请审核')
      return
    }

    if (data.is_completed) {
      studio.articleContent = data.values?.article_content || studio.articleContent
      studio.imageUrls = data.values?.image_urls || studio.imageUrls
      studio.postImages = data.values?.post_images || studio.postImages
      studio.workflowWarnings = data.values?.warnings || studio.workflowWarnings
      if (data.values?.node_metrics) studio.nodeMetrics = data.values.node_metrics
      studio.rememberPublish(data.values)
      studio.currentStep = 4
      if (data.values?.article_meta) studio.articleMeta = data.values.article_meta
      const [notice, noticeType] = studio.publishToast(studio.publishStatus)
      toast[noticeType === 'error' ? 'error' : noticeType === 'info' ? 'info' : 'success'](
        data.message || notice
      )
      studio.loadPostMetrics(studio.threadId)
      studio.loadPublishQr()
      if (activePublishStatuses.includes(studio.publishStatus)) studio.watchPublish(studio.threadId)
    }
    studio.loading = false
  },

  applyStartResult(data) {
    studio.workflowStatus = data.status || studio.workflowStatus
    studio.interruptInfo = data.interrupt_info ?? null
    const topics = data.values?.generated_topics?.length
      ? data.values.generated_topics
      : data.interrupt_info?.options || []
    if (topics.length) studio.generatedTopics = topics
    studio.productContext = data.values?.product_context || []
    studio.workflowWarnings = data.values?.warnings || []
    if (data.values?.node_metrics) studio.nodeMetrics = data.values.node_metrics
    studio.currentStep = 1
    studio.loading = false
    toast.success('选题已生成，请选择一个继续')
  },

  applySettled(settled) {
    if (!settled) return
    if (settled.action === 'select_topic') studio.applyReviewResult(settled.data, '文案已生成，请审核', 'success')
    else if (settled.action === 'reject') studio.applyReviewResult(settled.data, '文案已重写，请重新审核', 'info')
    else if (settled.action === 'approve') studio.applyApproveResult(settled.data)
    else if (settled.action === 'revise_image') studio.applyApproveResult(settled.data, '已按意见重画，请继续审核')
    else if (settled.action === 'start') studio.applyStartResult(settled.data)
  },

  applyInflightView(id, action) {
    studio.loading = true
    if (action === 'start') {
      studio.currentStep = 1
      return
    }
    if (action === 'select_topic' || action === 'reject') {
      studio.currentStep = 2
      const buffered = articleBuffers.get(id)
      if (buffered) studio.articleContent = buffered
      return
    }
    if (action === 'approve' || action === 'revise_image') studio.currentStep = 3
  },

  publishToast(status) {
    if (status === 'published') {
      return [studio.activeStyle === 'wechat' && studio.publishChannel === 'browser' ? '公众号已确认发表' : '已提交到平台', 'success']
    }
    if (status === 'awaiting_scan') return ['请管理员扫码完成发表', 'info']
    if (status === 'verifying') return ['正在自动核对公众号发表记录', 'info']
    if (status === 'unknown') return ['请到平台后台核对是否已发表', 'info']
    if (status === 'publishing') return ['正在后台发布', 'info']
    if (status === 'failed') return ['发布未成功', 'error']
    if (status === 'skipped') return ['内容已完成，发布未开启', 'info']
    return [DONE_LABELS[studio.activeStyle], 'success']
  },

  /* ------------------------------- Actions -------------------------------- */
  async handleStart() {
    if (!studio.topicDirection.trim() || studio.loading) return
    const seqAtStart = viewSeq
    const startedStyle = studio.activeStyle
    const startTime = performance.now()
    let startedThreadId = ''
    studio.loading = true
    studio.generatedTopics = []
    studio.topicFirstPaintMs = null
    studio.topicsReadyMs = null
    studio.currentStep = 1

    const stillOnThisStart = () => viewSeq === seqAtStart || studio.isViewing(startedThreadId)
    const recordPaint = (field) => {
      nextTick(() => {
        if (document.hidden) return
        requestAnimationFrame(() => requestAnimationFrame(() => {
          if (stillOnThisStart() && studio.currentStep === 1) {
            studio[field] = performance.now() - startTime
          }
        }))
      })
    }

    try {
      await streamStartWorkflow(
        {
          productName: studio.topicDirection.trim(),
          productId: studio.productId.trim(),
          sourceId: studio.sourceId,
          contentStyle: studio.activeStyle
        },
        {
          onInit: (data) => {
            if (!data.thread_id) return
            startedThreadId = data.thread_id
            studio.rememberInflight(startedThreadId, 'start')
            if (viewSeq === seqAtStart) studio.threadId = data.thread_id
            if (stillOnThisStart()) studio.addStreamLog('init', data, 'start')
          },
          onStart: (data) => {
            if (stillOnThisStart()) studio.addStreamLog('start', data, 'start')
          },
          onTopic: (title) => {
            if (!stillOnThisStart() || !title || studio.generatedTopics.includes(title)) return
            studio.generatedTopics.push(title)
            if (studio.generatedTopics.length === 1) recordPaint('topicFirstPaintMs')
          },
          onDone: (data) => {
            if (startedThreadId) studio.rememberSettled(startedThreadId, 'start', data)
            threads.setPlatform(startedStyle)
            threads.refresh()
            if (!stillOnThisStart()) return
            studio.addStreamLog('done', data, 'start')
            const hadPreview = studio.generatedTopics.length > 0
            studio.applyStartResult(data)
            if (!hadPreview && studio.generatedTopics.length) recordPaint('topicFirstPaintMs')
            recordPaint('topicsReadyMs')
          },
          onError: (message) => {
            if (startedThreadId) studio.forgetThreadJob(startedThreadId)
            if (!stillOnThisStart()) return
            studio.addStreamLog('error', { message }, 'start')
            studio.loading = false
            studio.currentStep = 0
            toast.error(`启动失败: ${message}`)
          }
        }
      )
    } catch (error) {
      if (startedThreadId) studio.forgetThreadJob(startedThreadId)
      if (viewSeq !== seqAtStart && !studio.isViewing(startedThreadId)) return
      studio.loading = false
      studio.currentStep = 0
      toast.error(`启动失败: ${apiErrorMessage(error)}`)
    }
  },

  async handleSelectTopic() {
    if (!studio.selectedTopic) return
    const requestThreadId = studio.threadId
    studio.rememberInflight(requestThreadId, 'select_topic')
    articleBuffers.set(requestThreadId, '')
    studio.loading = true
    studio.currentStep = 2
    studio.articleContent = ''
    studio.articleMeta = {}
    const log = (type, data) => {
      if (studio.isViewing(requestThreadId)) studio.addStreamLog(type, data, 'select_topic')
    }

    try {
      await streamSelectTopic(requestThreadId, studio.selectedTopic, {
        onStart: (data) => log('start', data),
        onLlmStart: (data) => log('llm_start', data),
        onLlmToken: (content) => {
          studio.appendArticleToken(requestThreadId, content)
          log('llm_token', content)
        },
        onLlmEnd: (data) => log('llm_end', data),
        onUpdate: (node, output) => {
          if (!studio.isViewing(requestThreadId)) return
          studio.addStreamLog('update', { node, output }, 'select_topic')
          if (node === 'write_draft' && output.article_content) studio.articleContent = output.article_content
          if (output.article_meta) studio.articleMeta = output.article_meta
          if (output.node_metrics) studio.nodeMetrics = output.node_metrics
        },
        onDone: (data) => {
          studio.rememberSettled(requestThreadId, 'select_topic', data)
          threads.refresh()
          if (!studio.isViewing(requestThreadId)) return
          studio.addStreamLog('done', data, 'select_topic')
          studio.applyReviewResult(data, '文案已生成，请审核', 'success')
        },
        onError: (message) => {
          studio.forgetThreadJob(requestThreadId)
          if (!studio.isViewing(requestThreadId)) return
          studio.addStreamLog('error', { message }, 'select_topic')
          studio.loading = false
          studio.currentStep = 1
          toast.error(`操作失败: ${message}`)
        }
      })
    } catch (error) {
      studio.forgetThreadJob(requestThreadId)
      if (!studio.isViewing(requestThreadId)) return
      studio.loading = false
      studio.currentStep = 1
      toast.error(`操作失败: ${apiErrorMessage(error)}`)
    }
  },

  async handleApprove() {
    const requestThreadId = studio.threadId
    studio.rememberInflight(requestThreadId, 'approve')
    studio.loading = true
    studio.currentStep = 3
    const log = (type, data) => {
      if (studio.isViewing(requestThreadId)) studio.addStreamLog(type, data, 'approve')
    }

    try {
      await streamApproveArticle(requestThreadId, {
        onStart: (data) => log('start', data),
        onUpdate: (node, output) => {
          if (!studio.isViewing(requestThreadId)) return
          studio.addStreamLog('update', { node, output }, 'approve')
          if (output.image_urls) studio.imageUrls = output.image_urls
          if (output.node_metrics) studio.nodeMetrics = output.node_metrics
        },
        onDone: (data) => {
          studio.rememberSettled(requestThreadId, 'approve', data)
          threads.refresh()
          if (!studio.isViewing(requestThreadId)) return
          studio.addStreamLog('done', data, 'approve')
          studio.applyApproveResult(data)
        },
        onError: (message) => {
          studio.forgetThreadJob(requestThreadId)
          if (!studio.isViewing(requestThreadId)) return
          studio.addStreamLog('error', { message }, 'approve')
          studio.loading = false
          studio.currentStep = 2
          toast.error(`操作失败: ${message}`)
        }
      })
    } catch (error) {
      studio.forgetThreadJob(requestThreadId)
      if (!studio.isViewing(requestThreadId)) return
      studio.loading = false
      studio.currentStep = 2
      toast.error(`操作失败: ${apiErrorMessage(error)}`)
    }
  },

  async handleApproveImages() {
    const requestThreadId = studio.threadId
    studio.rememberInflight(requestThreadId, 'approve')
    studio.loading = true
    try {
      await streamApproveArticle(requestThreadId, {
        onDone: (data) => {
          studio.rememberSettled(requestThreadId, 'approve', data)
          threads.refresh()
          if (!studio.isViewing(requestThreadId)) return
          studio.applyApproveResult(data)
        },
        onError: (message) => {
          studio.forgetThreadJob(requestThreadId)
          if (!studio.isViewing(requestThreadId)) return
          studio.loading = false
          studio.currentStep = 3
          toast.error(`操作失败: ${message}`)
        }
      })
    } catch (error) {
      studio.forgetThreadJob(requestThreadId)
      if (!studio.isViewing(requestThreadId)) return
      studio.loading = false
      studio.currentStep = 3
      toast.error(`操作失败: ${apiErrorMessage(error)}`)
    }
  },

  async handleReject() {
    const requestThreadId = studio.threadId
    const currentFeedback = studio.feedback
    studio.rememberInflight(requestThreadId, 'reject')
    articleBuffers.set(requestThreadId, '')
    studio.loading = true
    studio.articleContent = ''
    studio.articleMeta = {}
    studio.feedback = ''
    const log = (type, data) => {
      if (studio.isViewing(requestThreadId)) studio.addStreamLog(type, data, 'reject')
    }

    try {
      await streamRejectArticle(requestThreadId, currentFeedback, {
        onStart: (data) => log('start', data),
        onLlmStart: (data) => log('llm_start', data),
        onLlmToken: (content) => {
          studio.appendArticleToken(requestThreadId, content)
          log('llm_token', content)
        },
        onLlmEnd: (data) => log('llm_end', data),
        onUpdate: (node, output) => {
          if (!studio.isViewing(requestThreadId)) return
          studio.addStreamLog('update', { node, output }, 'reject')
          if (node === 'write_draft' && output.article_content) studio.articleContent = output.article_content
          if (output.article_meta) studio.articleMeta = output.article_meta
          if (output.node_metrics) studio.nodeMetrics = output.node_metrics
        },
        onDone: (data) => {
          studio.rememberSettled(requestThreadId, 'reject', data)
          threads.refresh()
          if (!studio.isViewing(requestThreadId)) return
          studio.addStreamLog('done', data, 'reject')
          studio.applyReviewResult(data, '文案已重写，请重新审核', 'info')
        },
        onError: (message) => {
          studio.forgetThreadJob(requestThreadId)
          if (!studio.isViewing(requestThreadId)) return
          studio.addStreamLog('error', { message }, 'reject')
          studio.loading = false
          toast.error(`操作失败: ${message}`)
        }
      })
    } catch (error) {
      studio.forgetThreadJob(requestThreadId)
      if (!studio.isViewing(requestThreadId)) return
      studio.loading = false
      toast.error(`操作失败: ${apiErrorMessage(error)}`)
    }
  },

  async handleReviseImage(index) {
    const note = (studio.imageNotes[index] || '').trim()
    if (!note) return
    const requestThreadId = studio.threadId
    studio.rememberInflight(requestThreadId, 'revise_image')
    studio.revisingIndex = index
    studio.loading = true
    try {
      const data = await reviseImage(requestThreadId, index, note)
      const payload = studio.resumePayload(data)
      studio.rememberSettled(requestThreadId, 'revise_image', payload)
      threads.refresh()
      if (!studio.isViewing(requestThreadId)) return
      studio.applyApproveResult(payload, '已按意见重画，请继续审核')
    } catch (error) {
      studio.forgetThreadJob(requestThreadId)
      studio.revisingIndex = null
      if (!studio.isViewing(requestThreadId)) return
      studio.loading = false
      studio.currentStep = 3
      toast.error(`重画失败: ${apiErrorMessage(error)}`)
    }
  },

  async handleRepublish() {
    const requestThreadId = studio.threadId
    if (!requestThreadId || !studio.canRepublish || studio.loading || studio.publishStatus === 'publishing') return
    const confirmedRetry = studio.needsDouyinRetryConfirmation
    if (confirmedRetry) {
      const confirmed = await askConfirm({
        title: '确认抖音后台没有这条作品？',
        description: `请确认发布时的抖音账号里，作品管理没有《${studio.postTitle}》，包括审核中的作品。确认后将重新提交原文和配图。`,
        confirmText: '确认未发布，重新提交',
        cancelText: '先不重发',
        focusCancel: true
      })
      if (!confirmed || !studio.isViewing(requestThreadId) || studio.loading || !studio.needsDouyinRetryConfirmation) return
    }
    const priorStatus = studio.publishStatus
    const priorError = studio.publishError
    studio.loading = true
    studio.publishError = ''
    studio.publishStatus = 'running'
    try {
      const data = await republishThread(requestThreadId, confirmedRetry)
      if (requestThreadId !== studio.threadId) return
      studio.applyApproveResult(resumeView(data))
      threads.refresh()
    } catch (error) {
      if (requestThreadId !== studio.threadId) return
      studio.loading = false
      studio.publishStatus = priorStatus
      studio.publishError = priorError
      toast.error(apiErrorMessage(error, '发布失败'))
    }
  },

  async loadPostMetrics(id) {
    if (!id) {
      studio.postMetric = null
      studio.metricDelta = null
      return
    }
    try {
      const data = await getThreadMetrics(id)
      if (id !== studio.threadId) return
      studio.postMetric = data.latest
      studio.metricDelta = data.delta
    } catch {
      if (id !== studio.threadId) return
      studio.postMetric = null
      studio.metricDelta = null
    }
  },

  async importMetrics() {
    studio.importingMetrics = true
    try {
      const data = await importPlatformMetrics()
      await studio.loadPostMetrics(studio.threadId)
      const detail = data.wechat_error
        ? `表格已导入。公众号数据未能拉取：${data.wechat_error}`
        : `已导入 ${data.rows} 条，匹配 ${data.matched} 条`
      toast[data.wechat_error ? 'info' : 'success'](detail)
    } catch (error) {
      toast.error(apiErrorMessage(error, '导入失败'))
    } finally {
      studio.importingMetrics = false
    }
  },

  onProductTyping() {
    studio.sourceId = ''
    studio.productId = ''
    clearTimeout(suggestTimer)
    const query = studio.topicDirection.trim()
    if (!query) {
      studio.productSuggestions = []
      return
    }
    suggestTimer = window.setTimeout(async () => {
      try {
        const result = await searchKnowledge(query)
        studio.productSuggestions = result.items || []
      } catch {
        studio.productSuggestions = []
      }
    }, 240)
  },

  pickProduct(item) {
    studio.topicDirection = item.product_name || ''
    studio.productId = item.product_id || ''
    studio.sourceId = item.source_id || ''
    studio.productSuggestions = []
  },

  hideMissing(index) {
    studio.hiddenMissing = { ...studio.hiddenMissing, [index]: true }
  },

  imageSourceLabel(image) {
    if (image?.source === 'library') return '素材库实拍'
    if (image?.source === 'generated') return 'AI 生成'
    return '缺图'
  },

  imageSourceClass(image) {
    if (image?.source === 'library') return 'is-library'
    if (image?.source === 'generated') return 'is-generated'
    return 'is-missing'
  },

  formatWhen,

  /* -------------------------------- Export -------------------------------- */
  async exportPostHtml() {
    if (studio.exporting) return
    studio.exporting = true
    try {
      const images = []
      let missed = 0
      for (const url of studio.imageUrls) {
        try {
          images.push(await embedImage(url))
        } catch {
          missed += 1
        }
      }
      const html = buildPostDocument(images)
      const blob = new Blob([html], { type: 'text/html;charset=utf-8' })
      const link = document.createElement('a')
      const objectUrl = URL.createObjectURL(blob)
      link.href = objectUrl
      link.download = postFileName()
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(objectUrl)
      if (missed > 0) toast.info(`有 ${missed} 张图片未能嵌入，其余内容已导出`)
    } catch (error) {
      toast.error(`导出失败: ${error.message}`)
    } finally {
      studio.exporting = false
    }
  }
})

function stopPublishPoll() {
  if (publishTimer) {
    window.clearInterval(publishTimer)
    publishTimer = 0
  }
}

async function refreshPublish(id) {
  const data = await getWorkflowState(id)
  if (id !== studio.threadId) return
  const values = data.values || {}
  const previous = studio.publishStatus
  if (data.status) studio.workflowStatus = data.status
  if (values.publish_status) studio.rememberPublish(values)
  if (studio.publishStatus && studio.publishStatus !== 'publishing') {
    if (!activePublishStatuses.includes(studio.publishStatus)) stopPublishPoll()
    if (studio.publishStatus !== previous) {
      threads.refresh()
      const [notice, noticeType] = studio.publishToast(studio.publishStatus)
      toast[noticeType === 'error' ? 'error' : noticeType === 'info' ? 'info' : 'success'](notice)
      studio.loadPublishQr()
    }
  }
}

function settledIsAhead(state, settled) {
  if (!settled?.data) return false
  const serverStep = studio.determineCurrentStep(state)
  const serverValues = state.values || {}
  if (settled.action === 'approve' && settled.data.is_completed) return serverStep < 4
  if (settled.action === 'approve' && settled.data.interrupt_info?.action_required === 'review_images') {
    return state.interrupt_info?.action_required !== 'review_images'
  }
  if (settled.action === 'revise_image') {
    const nextImages = settled.data.values?.post_images || []
    const serverImages = serverValues.post_images || []
    return JSON.stringify(nextImages) !== JSON.stringify(serverImages)
  }
  if (settled.action === 'select_topic' || settled.action === 'reject') {
    const nextArticle = settled.data.values?.article_content || ''
    return Boolean(nextArticle) && nextArticle !== (serverValues.article_content || '')
  }
  if (settled.action === 'start') {
    const topics = settled.data.values?.generated_topics || settled.data.interrupt_info?.options || []
    return topics.length > 0 && (serverValues.generated_topics || []).length === 0
  }
  return false
}

/* --------------------------- Export document ----------------------------- */
function postTitle() {
  return (studio.selectedTopic || '').trim() || '未命名'
}

function postFileName() {
  const safe = postTitle().replace(/[\\/:*?"<>|\u0000-\u001f]/g, '').trim().slice(0, 40)
  return `${safe || '产品笔记'}.html`
}

function blobToDataUrl(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(reader.error || new Error('读取图片失败'))
    reader.readAsDataURL(blob)
  })
}

async function embedImage(url) {
  const absolute = new URL(url, window.location.origin).href
  const response = await fetch(absolute)
  if (!response.ok) throw new Error(`图片加载失败 (${response.status})`)
  return blobToDataUrl(await response.blob())
}

function buildPostDocument(images) {
  const title = escapeHtml(postTitle())
  const width = 560
  const figures = images
    .map((src, index) => {
      const label = index === 0 ? '封面' : `配图 ${index + 1}`
      const badge = index === 0 ? '<span class="cover">封面</span>' : ''
      return `<figure>${badge}<img style="aspect-ratio: 3 / 4" src="${src}" alt="${escapeHtml(label)}"></figure>`
    })
    .join('')
  const gallery = figures ? `<div class="images">${figures}</div>` : '<p class="empty">这次没有配图。</p>'
  const body = studio.articleHtml || '<p class="empty">这条还没有文案。</p>'
  return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${title}</title>
<style>
  body { margin: 0; background: #F5F6F8; color: #12141A; font-family: "PingFang SC", "Microsoft YaHei", sans-serif; }
  .note { width: min(${width}px, calc(100% - 32px)); margin: 28px auto; padding: 24px; background: #FFFFFF; border: 1px solid #E5E8EE; border-radius: 14px; }
  .images { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 12px; margin-bottom: 18px; }
  figure { position: relative; margin: 0; }
  img { width: 100%; object-fit: cover; border-radius: 8px; display: block; background: #F1F3F6; }
  .cover { position: absolute; top: 8px; left: 8px; padding: 2px 8px; border-radius: 6px; background: #D8382F; color: #FFFFFF; font-size: 11px; font-weight: 600; }
  h1 { margin: 0 0 12px; font-size: 20px; line-height: 1.35; }
  .body { font-size: 15px; line-height: 1.8; }
  .body p { margin: 0 0 12px; }
  .body h1, .body h2, .body h3 { margin: 16px 0 8px; font-size: 17px; line-height: 1.4; }
  .body ul, .body ol { margin: 0 0 12px; padding-left: 1.2em; }
  .empty { margin: 0 0 16px; color: #69707D; }
</style>
</head>
<body>
<article class="note">
${gallery}
<h1>${title}</h1>
<div class="body">${body}</div>
</article>
</body>
</html>`
}
