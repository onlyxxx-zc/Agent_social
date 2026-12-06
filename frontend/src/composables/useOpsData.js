import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, reactive, ref } from 'vue'
import {
  connectPlatformAccount,
  disconnectPlatformAccount,
  getOpsRefreshStatus,
  getPlatformConnState,
  getPlatformFeed,
  listProductCovers,
  triggerOpsRefresh,
  updateContentCover
} from '@/api'
import { apiErrorMessage } from '@/api/client'
import { PLATFORMS } from '@/utils/constants'
import { buildDemoFeeds } from '@/utils/demoData'
import { toast } from '@/stores/toast'

const PAGE_SIZE = 10

function isoDay(date) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function parseDate(value) {
  if (!value) return null
  const parsed = new Date(String(value).replace(/\./g, '-').replace(/\//g, '-'))
  return Number.isNaN(parsed.getTime()) ? null : parsed
}

function withinDays(dateStr, days) {
  const parsed = parseDate(dateStr)
  if (!parsed) return false
  const diffDays = (Date.now() - parsed.getTime()) / (1000 * 60 * 60 * 24)
  return diffDays >= -1 && diffDays <= days + 0.5
}

function percentileRank(values, value) {
  const count = values.length
  if (count <= 1) return 50
  const less = values.filter((item) => item < value).length
  const equal = values.filter((item) => item === value).length
  return ((less + (equal - 1) / 2) / (count - 1)) * 100
}

function niceMax(value) {
  if (value <= 0) return 1
  const exponent = Math.pow(10, Math.floor(Math.log10(value)))
  const fraction = value / exponent
  const nice = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 2.5 ? 2.5 : fraction <= 5 ? 5 : 10
  return nice * exponent
}

export function useOpsData() {
  const activeTab = ref('overview')
  const initialLoading = ref(true)
  const loadError = ref('')
  const syncing = ref(false)
  const demoMode = ref(false)

  const feeds = reactive({ xhs: null, douyin: null, wechat: null })
  const states = reactive({ xhs: null, douyin: null, wechat: null })

  const filterPlatform = ref('all')
  const searchQuery = ref('')
  const timeWindow = ref('30')
  const sortBy = ref('total')
  const currentPage = ref(1)
  const reviewDays = ref(7)

  const selectedItem = ref(null)
  const coverTarget = ref(null)
  const coverOptions = ref([])
  const coversLoading = ref(false)
  const coverQuery = ref('')
  const savingCover = ref(false)
  const connectingPid = ref('')

  let pollTimer = 0
  let qrPollTimer = 0
  let douyinLoginWindow = null

  /* ------------------------------- Derived -------------------------------- */
  const activeFeeds = computed(() => (demoMode.value ? buildDemoFeeds() : feeds))
  // Demo mode supplies sample metrics while account connection state always
  // comes from the live platform sessions.
  const activeStates = computed(() => states)
  const displayError = computed(() => (demoMode.value ? '' : loadError.value))

  const scoredContents = computed(() => {
    const rows = []
    for (const platform of PLATFORMS) {
      const feed = activeFeeds.value[platform.id]
      if (!feed || !Array.isArray(feed.contents)) continue
      const collectedAt = feed.collectedAt || ''
      feed.contents.forEach((raw, index) => {
        const views = Number(raw.read ?? raw.plays ?? raw.reads ?? 0) || 0
        const likes = Number(raw.likes ?? 0) || 0
        const collects = Number(raw.collects ?? 0) || 0
        const comments = Number(raw.comments ?? 0) || 0
        const shares = Number(raw.shares ?? 0) || 0
        const fansGain = Number(raw.fansGain ?? 0) || 0
        const date = raw.postDate || raw.date || ''
        const interactions = likes + collects + comments + shares
        const engRate = views > 0 ? (interactions / views) * 100 : 0
        const weightedInter = likes + collects * 1.5 + comments * 2 + shares * 1.5
        const iRaw = views > 0 ? (weightedInter / views) * 100 : null
        const cRaw = views > 0 ? (fansGain / views) * 100 : null

        let qRaw = null
        if (platform.id === 'xhs' && raw.ctr) {
          const parsed = parseFloat(String(raw.ctr).replace('%', ''))
          if (Number.isFinite(parsed)) qRaw = parsed
        } else if (platform.id === 'douyin' && raw.finish && raw.finish !== '-') {
          const parsed = parseFloat(String(raw.finish).replace('%', ''))
          if (Number.isFinite(parsed)) qRaw = parsed
        }

        rows.push({
          uid: `${platform.id}::${raw.title || index}::${date}`,
          platform: platform.id,
          title: raw.title || '未命名内容',
          date,
          views,
          likes,
          collects,
          comments,
          shares,
          fansGain,
          interactions,
          engRate,
          cover: raw.cover || null,
          coverAssetId: raw.coverAssetId || '',
          coverProductName: raw.coverProductName || '',
          coverSource: raw.coverSource || '',
          collectedAt,
          inWindow: withinDays(date, 30),
          _iRaw: iRaw,
          _cRaw: cRaw,
          _qRaw: qRaw,
          r: null,
          q: null,
          i: null,
          c: null,
          total: null
        })
      })
    }

    const clamp = (value) => Math.max(0, Math.min(100, value))
    const weight = { r: 0.25, q: 0.3, i: 0.3, c: 0.15 }
    const cap = { q: { xhs: 20, douyin: 30 }, i: 10, c: 1 }

    for (const platform of PLATFORMS) {
      const group = rows.filter(
        (item) => item.platform === platform.id && item.inWindow && item.views > 0
      )
      if (!group.length) continue
      const sortedViews = group.map((item) => item.views).sort((a, b) => a - b)
      const median = sortedViews[Math.floor(sortedViews.length / 2)] || 1
      const usePercentile = group.length >= 3
      const pctOf = (key) => {
        const values = group.map((item) => item[key]).filter((value) => value != null)
        return (item) => (item[key] == null ? null : percentileRank(values, item[key]))
      }
      const pR = pctOf('views')
      const pQ = pctOf('_qRaw')
      const pI = pctOf('_iRaw')
      const pC = pctOf('_cRaw')

      for (const item of group) {
        const absR = clamp((item.views / median) * 50)
        const qCap = cap.q[platform.id] || 25
        const absQ = item._qRaw == null ? null : clamp((item._qRaw / qCap) * 100)
        const absI = item._iRaw == null ? null : clamp((item._iRaw / cap.i) * 100)
        const absC = item._cRaw == null ? null : clamp((item._cRaw / cap.c) * 100)
        const mix = (pct, abs) => {
          if (abs == null) return null
          if (!usePercentile || pct == null) return Math.round(abs)
          return Math.round(pct * 0.6 + abs * 0.4)
        }
        item.r = mix(pR(item), absR)
        item.q = mix(pQ(item), absQ)
        item.i = mix(pI(item), absI)
        item.c = mix(pC(item), absC)
      }
    }

    for (const item of rows) {
      if (!item.inWindow || item.r == null) {
        item.r = item.q = item.i = item.c = item.total = null
        continue
      }
      const parts = [
        [item.r, weight.r],
        [item.i, weight.i],
        [item.c, weight.c]
      ]
      if (item.q != null) parts.push([item.q, weight.q])
      const wsum = parts.reduce((sum, pair) => sum + pair[1], 0)
      item.total = Math.round(parts.reduce((sum, pair) => sum + pair[0] * pair[1], 0) / wsum)
    }

    return rows.sort((a, b) => {
      const ta = a.total ?? -1
      const tb = b.total ?? -1
      if (tb !== ta) return tb - ta
      return b.views - a.views
    })
  })

  const inWindowContents = computed(() => scoredContents.value.filter((item) => item.inWindow))

  const windowTotals = computed(() =>
    inWindowContents.value.reduce(
      (acc, item) => {
        acc.views += item.views
        acc.likes += item.likes
        acc.collects += item.collects
        acc.comments += item.comments
        acc.shares += item.shares
        acc.interactions += item.interactions
        return acc
      },
      { views: 0, likes: 0, collects: 0, comments: 0, shares: 0, interactions: 0 }
    )
  )

  const avgScore = computed(() => {
    const scored = inWindowContents.value.filter((item) => item.total !== null)
    if (!scored.length) return null
    return Math.round(scored.reduce((sum, item) => sum + item.total, 0) / scored.length)
  })

  const activePlatformCount = computed(
    () => new Set(inWindowContents.value.map((item) => item.platform)).size
  )

  const platformSummaries = computed(() =>
    PLATFORMS.map((platform) => {
      const state = activeStates.value[platform.id] || {}
      const feed = activeFeeds.value[platform.id] || {}
      const items = inWindowContents.value.filter((item) => item.platform === platform.id)
      const fans = Number(feed.account?.fans || 0) || 0
      return {
        ...platform,
        state: state.state || 'disconnected',
        connected: state.state === 'connected',
        qr: state.qr || '',
        message: state.message || '',
        fans,
        count: items.length,
        views: items.reduce((sum, item) => sum + item.views, 0)
      }
    })
  )

  const connectedCount = computed(() => platformSummaries.value.filter((item) => item.connected).length)
  const totalFans = computed(() =>
    platformSummaries.value.filter((item) => item.connected).reduce((sum, item) => sum + item.fans, 0)
  )

  const latestCollectedIso = computed(() => {
    const times = PLATFORMS.map((platform) => feeds[platform.id]?.collectedAt).filter(Boolean).sort()
    return times[times.length - 1] || ''
  })

  const latestContent = computed(() => {
    if (!scoredContents.value.length) return null
    return [...scoredContents.value].sort((a, b) => String(b.date || '').localeCompare(String(a.date || '')))[0]
  })

  /* ------------------------------ Chart data ------------------------------- */
  const trendLabels = computed(() => {
    const labels = []
    for (let offset = 29; offset >= 0; offset -= 1) {
      const date = new Date()
      date.setHours(12, 0, 0, 0)
      date.setDate(date.getDate() - offset)
      labels.push(isoDay(date))
    }
    return labels
  })

  const dailyAggregate = computed(() => {
    const map = new Map()
    for (const item of inWindowContents.value) {
      const key = String(item.date || '').slice(0, 10)
      if (!map.has(key)) map.set(key, { views: 0, interactions: 0, count: 0, scoreSum: 0, scoreCount: 0 })
      const bucket = map.get(key)
      bucket.views += item.views
      bucket.interactions += item.interactions
      bucket.count += 1
      if (item.total !== null) {
        bucket.scoreSum += item.total
        bucket.scoreCount += 1
      }
    }
    return map
  })

  const trendViews = computed(() =>
    trendLabels.value.map((label) => dailyAggregate.value.get(label)?.views || 0)
  )

  const trendInteractions = computed(() =>
    trendLabels.value.map((label) => dailyAggregate.value.get(label)?.interactions || 0)
  )

  const trendSeries = computed(() => [
    { key: 'views', label: '阅读 / 播放', color: 'var(--chart-1)', values: trendViews.value },
    { key: 'interactions', label: '互动量', color: 'var(--chart-2)', values: trendInteractions.value }
  ])

  const recentContents = computed(() =>
    [...inWindowContents.value]
      .sort((a, b) => String(a.date || '').localeCompare(String(b.date || '')))
      .slice(-12)
  )

  const sparkViews = computed(() => recentContents.value.map((item) => item.views))
  const sparkInteractions = computed(() => recentContents.value.map((item) => item.interactions))
  const sparkScore = computed(() => recentContents.value.map((item) => item.total ?? 0))
  const sparkCount = computed(() =>
    trendLabels.value.slice(-10).map((label) => dailyAggregate.value.get(label)?.count || 0)
  )

  const platformShare = computed(() =>
    platformSummaries.value
      .map((platform) => ({
        id: platform.id,
        label: platform.name,
        value: platform.views,
        color: platform.color
      }))
      .filter((item) => item.value > 0)
      .sort((a, b) => b.value - a.value)
  )

  const interactionBreakdown = computed(() => [
    { key: 'likes', label: '点赞', value: windowTotals.value.likes, color: 'var(--chart-1)' },
    { key: 'collects', label: '收藏', value: windowTotals.value.collects, color: 'var(--chart-2)' },
    { key: 'comments', label: '评论', value: windowTotals.value.comments, color: 'var(--chart-3)' },
    { key: 'shares', label: '分享', value: windowTotals.value.shares, color: 'var(--chart-4)' }
  ])

  const rqicAverage = computed(() => {
    const scored = inWindowContents.value.filter((item) => item.total !== null)
    if (!scored.length) return null
    const keys = ['r', 'q', 'i', 'c']
    const result = { total: Math.round(scored.reduce((sum, item) => sum + item.total, 0) / scored.length) }
    keys.forEach((key) => {
      const values = scored.filter((item) => item[key] !== null).map((item) => item[key])
      result[key] = values.length ? Math.round(values.reduce((sum, value) => sum + value, 0) / values.length) : null
    })
    return result
  })

  const rqicAxes = computed(() => {
    const source = rqicAverage.value || {}
    return [
      { label: 'R 触达', value: source.r ?? null },
      { label: 'Q 质量', value: source.q ?? null },
      { label: 'I 互动', value: source.i ?? null },
      { label: 'C 转化', value: source.c ?? null }
    ]
  })

  const topByViews = computed(() =>
    [...inWindowContents.value]
      .filter((item) => item.views > 0)
      .sort((a, b) => b.views - a.views)
      .slice(0, 6)
      .map((item) => ({
        id: item.uid,
        label: item.title,
        value: item.views,
        color: item.platform === 'xhs' ? 'var(--chart-1)' : item.platform === 'douyin' ? 'var(--chart-2)' : 'var(--chart-3)',
        raw: item
      }))
  )

  const weekdaySeries = computed(() => {
    const labels = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
    const views = new Array(7).fill(0)
    const counts = new Array(7).fill(0)
    for (const item of inWindowContents.value) {
      const date = parseDate(item.date)
      if (!date) continue
      const index = (date.getDay() + 6) % 7
      views[index] += item.views
      counts[index] += 1
    }
    return { labels, views, counts }
  })

  const scoreBuckets = computed(() => {
    const buckets = [
      { label: '0–39', min: 0, max: 39, count: 0 },
      { label: '40–59', min: 40, max: 59, count: 0 },
      { label: '60–74', min: 60, max: 74, count: 0 },
      { label: '75–89', min: 75, max: 89, count: 0 },
      { label: '90–100', min: 90, max: 100, count: 0 }
    ]
    for (const item of inWindowContents.value) {
      if (item.total === null) continue
      const bucket = buckets.find((entry) => item.total >= entry.min && item.total <= entry.max)
      if (bucket) bucket.count += 1
    }
    return buckets
  })

  const scatterPoints = computed(() =>
    inWindowContents.value
      .filter((item) => item.views > 0)
      .map((item) => ({
        id: item.uid,
        label: item.title,
        x: item.views,
        y: item.engRate,
        size: item.interactions,
        color: item.platform === 'xhs' ? 'var(--chart-1)' : item.platform === 'douyin' ? 'var(--chart-2)' : 'var(--chart-3)',
        raw: item
      }))
  )

  const contentsMeta = computed(() => ({
    total: scoredContents.value.length,
    window: inWindowContents.value.length,
    scored: inWindowContents.value.filter((item) => item.total !== null).length
  }))

  /* ----------------------------- Contents tab ------------------------------ */
  const windowLabel = computed(() => {
    if (timeWindow.value === '7') return '近 7 天'
    if (timeWindow.value === '30') return '近 30 天'
    return '全部时间'
  })

  const filteredContents = computed(() => {
    const query = searchQuery.value.trim().toLowerCase()
    const list = scoredContents.value.filter((item) => {
      if (filterPlatform.value !== 'all' && item.platform !== filterPlatform.value) return false
      if (timeWindow.value === '7' && !withinDays(item.date, 7)) return false
      if (timeWindow.value === '30' && !item.inWindow) return false
      if (query) {
        const haystack = `${item.title} ${item.coverProductName}`.toLowerCase()
        if (!haystack.includes(query)) return false
      }
      return true
    })

    return [...list].sort((a, b) => {
      if (sortBy.value === 'views') return b.views - a.views
      if (sortBy.value === 'eng') return b.engRate - a.engRate
      if (sortBy.value === 'date') return String(b.date || '').localeCompare(String(a.date || ''))
      const ta = a.total ?? -1
      const tb = b.total ?? -1
      if (tb !== ta) return tb - ta
      return b.views - a.views
    })
  })

  const filteredPlatformCount = computed(
    () => new Set(filteredContents.value.map((item) => item.platform)).size
  )

  const filteredTotals = computed(() => {
    const list = filteredContents.value
    const views = list.reduce((sum, item) => sum + item.views, 0)
    const likes = list.reduce((sum, item) => sum + item.likes, 0)
    const collects = list.reduce((sum, item) => sum + item.collects, 0)
    const comments = list.reduce((sum, item) => sum + item.comments, 0)
    const interactions = list.reduce((sum, item) => sum + item.interactions, 0)
    const scored = list.filter((item) => item.total !== null)
    return {
      views,
      likes,
      collects,
      comments,
      avgEngRate: views > 0 ? (interactions / views) * 100 : 0,
      scoredCount: scored.length,
      avgScore: scored.length ? Math.round(scored.reduce((sum, item) => sum + item.total, 0) / scored.length) : null
    }
  })

  const totalPages = computed(() => Math.max(1, Math.ceil(filteredContents.value.length / PAGE_SIZE)))
  const pagedContents = computed(() => {
    const start = (currentPage.value - 1) * PAGE_SIZE
    return filteredContents.value.slice(start, start + PAGE_SIZE)
  })
  const pageStart = computed(() =>
    filteredContents.value.length ? (currentPage.value - 1) * PAGE_SIZE + 1 : 0
  )
  const pageEnd = computed(() => Math.min(currentPage.value * PAGE_SIZE, filteredContents.value.length))

  /* ------------------------------ Review tab ------------------------------- */
  const reviewContents = computed(() =>
    scoredContents.value.filter((item) => withinDays(item.date, reviewDays.value))
  )

  const reviewSummary = computed(() => {
    const list = reviewContents.value
    const views = list.reduce((sum, item) => sum + item.views, 0)
    const interactions = list.reduce((sum, item) => sum + item.interactions, 0)
    const fansGain = list.reduce((sum, item) => sum + item.fansGain, 0)
    const scored = list.filter((item) => item.total !== null)
    return {
      views,
      interactions,
      fansGain,
      count: list.length,
      engRate: views > 0 ? (interactions / views) * 100 : 0,
      avgScore: scored.length ? Math.round(scored.reduce((sum, item) => sum + item.total, 0) / scored.length) : null
    }
  })

  const previousSummary = computed(() => {
    const days = reviewDays.value
    const list = scoredContents.value.filter((item) => {
      const date = parseDate(item.date)
      if (!date) return false
      const diff = (Date.now() - date.getTime()) / (1000 * 60 * 60 * 24)
      return diff > days + 0.5 && diff <= days * 2 + 0.5
    })
    const views = list.reduce((sum, item) => sum + item.views, 0)
    const interactions = list.reduce((sum, item) => sum + item.interactions, 0)
    const scored = list.filter((item) => item.total !== null)
    return {
      views,
      interactions,
      count: list.length,
      avgScore: scored.length ? Math.round(scored.reduce((sum, item) => sum + item.total, 0) / scored.length) : null
    }
  })

  const reviewDaily = computed(() => {
    const days = reviewDays.value
    const current = new Array(days).fill(0)
    const previous = new Array(days).fill(0)
    const today = new Date()
    today.setHours(12, 0, 0, 0)

    for (const item of scoredContents.value) {
      const date = parseDate(item.date)
      if (!date) continue
      const diff = Math.floor((today.getTime() - date.getTime()) / (1000 * 60 * 60 * 24))
      if (diff >= 0 && diff < days) current[days - 1 - diff] += item.views
      else if (diff >= days && diff < days * 2) previous[days - 1 - (diff - days)] += item.views
    }

    return {
      labels: Array.from({ length: days }, (_, index) => `D${index + 1}`),
      series: [
        { label: '本期', color: 'var(--chart-1)', values: current },
        { label: '上期', color: 'var(--chart-5)', values: previous }
      ]
    }
  })

  const reviewBest = computed(() => {
    const ordered = [...reviewContents.value].sort(
      (a, b) => (b.total ?? -1) - (a.total ?? -1) || b.views - a.views
    )
    if (ordered.length <= 1) return ordered
    const bottomCount = Math.min(3, Math.floor(ordered.length / 2))
    return ordered.slice(0, Math.min(3, ordered.length - bottomCount))
  })

  const reviewLagging = computed(() => {
    const ordered = [...reviewContents.value].sort(
      (a, b) => (b.total ?? -1) - (a.total ?? -1) || b.views - a.views
    )
    if (ordered.length <= 1) return []
    const bottomCount = Math.min(3, Math.floor(ordered.length / 2))
    return ordered.slice(-bottomCount).reverse()
  })

  const reviewPlatformRows = computed(() =>
    PLATFORMS.map((platform) => {
      const list = reviewContents.value.filter((item) => item.platform === platform.id)
      const views = list.reduce((sum, item) => sum + item.views, 0)
      const interactions = list.reduce((sum, item) => sum + item.interactions, 0)
      const fansGain = list.reduce((sum, item) => sum + item.fansGain, 0)
      const scored = list.filter((item) => item.total !== null)
      return {
        ...platform,
        count: list.length,
        views,
        fansGain,
        engRate: views > 0 ? (interactions / views) * 100 : 0,
        avgScore: scored.length ? Math.round(scored.reduce((sum, item) => sum + item.total, 0) / scored.length) : null
      }
    })
  )

  const reviewFacts = computed(() => {
    const list = reviewContents.value
    if (!list.length) {
      return [`近 ${reviewDays.value} 天内暂未采集到新发布内容。可先同步账号数据，或在「内容创作」生成并发布新笔记。`]
    }
    const facts = [
      `近 ${reviewDays.value} 天共发布 ${list.length} 条内容，累计阅读/播放 ${reviewSummary.value.views.toLocaleString('zh-CN')}，综合互动率 ${reviewSummary.value.engRate.toFixed(1)}%。`
    ]
    if (reviewBest.value.length) {
      const top = reviewBest.value[0]
      facts.push(
        `表现最高条目为《${top.title}》（${platformName(top.platform)}），阅读/播放 ${top.views.toLocaleString('zh-CN')}，RQIC 总分 ${top.total ?? '—'}。`
      )
    }
    const zeroInteraction = list.filter((item) => item.interactions === 0).length
    if (zeroInteraction > 0) {
      facts.push(`有 ${zeroInteraction} 条内容互动量为 0，建议优先优化首图点击聚焦与正文结尾提问互动。`)
    }
    const disconnected = platformSummaries.value.filter((item) => !item.connected).map((item) => item.name)
    if (disconnected.length) {
      facts.push(`${disconnected.join('、')}尚未接入，接入后可跨平台横向对比转化效果。`)
    }
    return facts
  })

  /* -------------------------------- Covers --------------------------------- */
  const filteredCoverOptions = computed(() => {
    const query = coverQuery.value.trim().toLowerCase()
    if (!query) return coverOptions.value
    return coverOptions.value.filter((item) =>
      `${item.product_name} ${item.product_id} ${item.role}`.toLowerCase().includes(query)
    )
  })

  /* -------------------------------- Actions -------------------------------- */
  function platformName(pid) {
    return PLATFORMS.find((platform) => platform.id === pid)?.name || pid
  }

  async function loadAll() {
    loadError.value = ''
    try {
      // One flaky platform must never blank the whole dashboard.
      const results = await Promise.all(
        PLATFORMS.map(async (platform) => {
          const [feedResult, stateResult] = await Promise.allSettled([
            getPlatformFeed(platform.id),
            getPlatformConnState(platform.id)
          ])
          return {
            id: platform.id,
            feed: feedResult.status === 'fulfilled' ? feedResult.value : null,
            state:
              stateResult.status === 'fulfilled'
                ? stateResult.value
                : { state: 'disconnected', message: '', qr: '' },
            failed: feedResult.status === 'rejected' && stateResult.status === 'rejected'
          }
        })
      )

      let anySyncing = false
      let failedCount = 0
      for (const result of results) {
        if (result.feed) feeds[result.id] = result.feed
        if (result.state) states[result.id] = result.state
        if (result.failed) failedCount += 1
        if (result.feed?.syncing) anySyncing = true
      }

      if (failedCount === PLATFORMS.length) {
        loadError.value = '运营数据暂时无法加载，请检查后端服务后重试'
      }

      if (anySyncing && !syncing.value) {
        syncing.value = true
        startSyncPoll()
      }
      if (selectedItem.value) {
        const updated = scoredContents.value.find((item) => item.uid === selectedItem.value.uid)
        if (updated) selectedItem.value = updated
      }
    } catch (error) {
      loadError.value = apiErrorMessage(error, '运营数据加载失败')
    } finally {
      initialLoading.value = false
    }
  }

  function stopSyncPoll() {
    if (pollTimer) {
      window.clearInterval(pollTimer)
      pollTimer = 0
    }
  }

  function startSyncPoll() {
    stopSyncPoll()
    pollTimer = window.setInterval(async () => {
      try {
        const status = await getOpsRefreshStatus()
        if (!status.running) {
          stopSyncPoll()
          syncing.value = false
          await loadAll()
        }
      } catch {
        stopSyncPoll()
        syncing.value = false
      }
    }, 2200)
  }

  async function handleRefresh() {
    if (syncing.value || demoMode.value) return
    syncing.value = true
    loadError.value = ''
    try {
      await triggerOpsRefresh()
      startSyncPoll()
    } catch (error) {
      syncing.value = false
      loadError.value = apiErrorMessage(error, '同步触发失败')
    }
  }

  function stopQrPoll() {
    if (qrPollTimer) {
      window.clearInterval(qrPollTimer)
      qrPollTimer = 0
    }
  }

  function startQrPoll() {
    if (qrPollTimer) return
    qrPollTimer = window.setInterval(async () => {
      try {
        let stillWaiting = false
        for (const platform of PLATFORMS) {
          const state = await getPlatformConnState(platform.id)
          states[platform.id] = state
          if (['qr_ready', 'qr_loading', 'waiting_scan'].includes(state.state)) stillWaiting = true
          if (platform.id === 'douyin' && state.state === 'connected') {
            if (douyinLoginWindow && !douyinLoginWindow.closed) douyinLoginWindow.close()
            douyinLoginWindow = null
          }
        }
        if (!stillWaiting) {
          stopQrPoll()
          if (douyinLoginWindow && !douyinLoginWindow.closed) douyinLoginWindow.close()
          douyinLoginWindow = null
          await loadAll()
        }
      } catch {
        /* transient poll errors are ignored */
      }
    }, 2000)
  }

  async function handleConnect(pid) {
    connectingPid.value = pid
    if (pid === 'douyin') {
      douyinLoginWindow = window.open('/login-browser', 'douyin-project-login', 'popup,width=1360,height=980')
    }
    try {
      states[pid] = await connectPlatformAccount(pid)
      startQrPoll()
    } catch (error) {
      if (pid === 'douyin' && douyinLoginWindow && !douyinLoginWindow.closed) {
        douyinLoginWindow.close()
        douyinLoginWindow = null
      }
      loadError.value = apiErrorMessage(error, '打开平台登录失败')
    } finally {
      connectingPid.value = ''
    }
  }

  async function handleDisconnect(pid) {
    try {
      states[pid] = await disconnectPlatformAccount(pid)
      await loadAll()
    } catch (error) {
      loadError.value = apiErrorMessage(error, '断开连接失败')
    }
  }

  async function openCoverPicker(item) {
    coverTarget.value = item
    coverQuery.value = ''
    if (coverOptions.value.length === 0) {
      coversLoading.value = true
      try {
        const data = await listProductCovers()
        coverOptions.value = data.items || []
      } catch (error) {
        loadError.value = apiErrorMessage(error, '读取商品素材失败')
      } finally {
        coversLoading.value = false
      }
    }
  }

  function closeCoverPicker() {
    coverTarget.value = null
  }

  async function pickCover(assetId) {
    if (!coverTarget.value || savingCover.value) return
    savingCover.value = true
    try {
      const target = coverTarget.value
      await updateContentCover(target.platform, target.title, assetId)
      await loadAll()
      closeCoverPicker()
      toast.success(assetId ? '封面已更新' : '已恢复自动匹配')
    } catch (error) {
      loadError.value = apiErrorMessage(error, '更新封面失败')
    } finally {
      savingCover.value = false
    }
  }

  function jumpToPlatformContents(pid) {
    filterPlatform.value = pid
    currentPage.value = 1
    activeTab.value = 'contents'
  }

  function resetFilters() {
    filterPlatform.value = 'all'
    searchQuery.value = ''
    timeWindow.value = '30'
    sortBy.value = 'total'
    currentPage.value = 1
  }

  function toggleDemo() {
    demoMode.value = !demoMode.value
    if (demoMode.value) {
      toast.info('已切换示例指标；账号连接状态和同步时间仍显示真实数据')
    }
  }

  onMounted(loadAll)

  onDeactivated(() => {
    stopSyncPoll()
    stopQrPoll()
  })

  onActivated(() => {
    if (syncing.value) startSyncPoll()
  })

  onBeforeUnmount(() => {
    stopSyncPoll()
    stopQrPoll()
  })

  return {
    // state
    activeTab,
    initialLoading,
    loadError,
    displayError,
    syncing,
    demoMode,
    filterPlatform,
    searchQuery,
    timeWindow,
    sortBy,
    currentPage,
    reviewDays,
    selectedItem,
    coverTarget,
    coverOptions,
    coversLoading,
    coverQuery,
    savingCover,
    connectingPid,
    // derived
    scoredContents,
    inWindowContents,
    windowTotals,
    avgScore,
    activePlatformCount,
    platformSummaries,
    connectedCount,
    totalFans,
    latestCollectedIso,
    latestContent,
    contentsMeta,
    trendLabels,
    trendSeries,
    sparkViews,
    sparkInteractions,
    sparkCount,
    sparkScore,
    platformShare,
    interactionBreakdown,
    rqicAverage,
    rqicAxes,
    topByViews,
    weekdaySeries,
    scoreBuckets,
    scatterPoints,
    windowLabel,
    filteredContents,
    filteredPlatformCount,
    filteredTotals,
    totalPages,
    pagedContents,
    pageStart,
    pageEnd,
    reviewContents,
    reviewSummary,
    previousSummary,
    reviewDaily,
    reviewBest,
    reviewLagging,
    reviewPlatformRows,
    reviewFacts,
    filteredCoverOptions,
    // actions
    platformName,
    loadAll,
    handleRefresh,
    handleConnect,
    handleDisconnect,
    openCoverPicker,
    closeCoverPicker,
    pickCover,
    jumpToPlatformContents,
    resetFilters,
    toggleDemo
  }
}
