import { reactive } from 'vue'
import { deleteThread, getAllThreads } from '@/api'
import { HISTORY_TABS, normalizeStyle } from '@/utils/constants'
import { apiErrorMessage } from '@/api/client'
import { toast } from './toast'

function readHistoryPlatform() {
  try {
    const saved = localStorage.getItem('historyPlatform')
    return HISTORY_TABS.some((item) => item.id === saved) ? saved : 'xiaohongshu'
  } catch {
    return 'xiaohongshu'
  }
}

export function groupThreads(threads) {
  const buckets = { xiaohongshu: {}, douyin: {}, wechat: {} }
  threads.forEach((thread) => {
    const style = normalizeStyle(thread.content_style)
    const name = (thread.topic_direction || '').trim() || '未命名'
    if (!buckets[style][name]) buckets[style][name] = []
    buckets[style][name].push(thread)
  })
  return HISTORY_TABS.map((tab) => {
    const products = Object.entries(buckets[tab.id]).map(([product_name, items]) => ({
      product_name,
      threads: items
    }))
    return {
      content_style: tab.id,
      total: products.reduce((sum, item) => sum + item.threads.length, 0),
      products
    }
  })
}

export const threads = reactive({
  items: [],
  platforms: [],
  loading: false,
  refreshingInBackground: false,
  error: '',
  activePlatform: readHistoryPlatform(),
  collapsed: new Set(),
  refreshVersion: 0,

  get activeProducts() {
    const found = this.platforms.find((item) => item.content_style === this.activePlatform)
    return found?.products || []
  },

  get total() {
    return this.items.length
  },

  get hasPendingPublish() {
    return this.items.some((item) => ['publishing', 'awaiting_scan', 'publish_verifying'].includes(item.status))
  },

  setPlatform(id) {
    this.activePlatform = id
    try {
      localStorage.setItem('historyPlatform', id)
    } catch {
      /* ignore */
    }
  },

  isCollapsed(productName) {
    return this.collapsed.has(`${this.activePlatform}:${productName}`)
  },

  toggleGroup(productName) {
    const key = `${this.activePlatform}:${productName}`
    const next = new Set(this.collapsed)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    this.collapsed = next
  },

  async refresh({ background = false } = {}) {
    if (background && (this.loading || this.refreshingInBackground)) return
    const version = ++this.refreshVersion
    this.refreshingInBackground = background
    if (!background) {
      this.loading = true
      this.error = ''
    }
    try {
      const result = await getAllThreads()
      // Ignore a response started before logout or before a newer refresh.
      if (version !== this.refreshVersion) return
      this.error = ''
      this.items = result.threads || []
      const incoming = Array.isArray(result.platforms) ? result.platforms : []
      this.platforms = incoming.length
        ? HISTORY_TABS.map((tab) => {
            const found = incoming.find((item) => item.content_style === tab.id)
            return {
              content_style: tab.id,
              total: found?.total || 0,
              products: found?.products || []
            }
          })
        : groupThreads(this.items)
    } catch (error) {
      if (!background && version === this.refreshVersion) {
        this.error = apiErrorMessage(error, '获取历史记录失败')
      }
    } finally {
      if (version === this.refreshVersion) {
        this.loading = false
        this.refreshingInBackground = false
      }
    }
  },

  async remove(threadId) {
    try {
      await deleteThread(threadId)
      await this.refresh()
      toast.success('已删除该记录')
      return true
    } catch (error) {
      toast.error(apiErrorMessage(error, '删除失败'))
      return false
    }
  },

  reset() {
    this.refreshVersion += 1
    this.items = []
    this.platforms = []
    this.loading = false
    this.refreshingInBackground = false
    this.error = ''
  }
})
