/**
 * Deterministic demo dataset used ONLY when the user explicitly enables
 * "示例数据" on the ops dashboard. It never touches the backend.
 */

function mulberry32(seed) {
  let state = seed
  return function random() {
    state |= 0
    state = (state + 0x6d2b79f5) | 0
    let t = Math.imul(state ^ (state >>> 15), 1 | state)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function isoDaysAgo(days) {
  const date = new Date()
  date.setHours(9, 0, 0, 0)
  date.setDate(date.getDate() - days)
  return date.toISOString().slice(0, 10)
}

const TITLES = {
  xhs: [
    '后悔没早知道的登机箱技巧',
    '20 寸铝框箱到底能不能上飞机',
    '出差一周只带一个登机箱怎么装',
    '行李箱轮子静音改造实测',
    '被问爆的通勤托特包容量测评',
    '小个子也能驾驭的 24 寸行李箱',
    '旅行收纳袋这样用能多装 30%',
    '用了三个月才敢推荐的登机箱'
  ],
  douyin: [
    '三秒开箱：这个登机箱藏了 5 个暗格',
    '机场实测｜铝框箱抗压到底行不行',
    '出差党必看：一周行李极简打包',
    '行李箱轮子噪音对比，结果意外',
    '20 寸 vs 24 寸，到底买哪个',
    '开箱测评：三百块的箱子能有多能打'
  ],
  wechat: [
    '一份写给差旅新人的登机箱选购指南',
    '我们拆了 6 款登机箱，发现了这些细节',
    '从收纳到托运：行李箱使用全攻略',
    '为什么你的行李箱总在机场被拦下'
  ]
}

const BASE = {
  xhs: { reads: 1800, ctr: [9, 17] },
  douyin: { reads: 9000, finish: [22, 46] },
  wechat: { reads: 620, ctr: null }
}

function buildContents(platform, random) {
  const titles = TITLES[platform]
  const base = BASE[platform]
  const days = [0, 2, 4, 6, 9, 12, 16, 21, 26]
  return titles.map((title, index) => {
    const views = Math.round(base.reads * (0.45 + random() * 2.1) * (index === 0 ? 1.9 : 1))
    const rate = 0.025 + random() * 0.06
    const interactions = Math.round(views * rate)
    const likes = Math.round(interactions * 0.56)
    const collects = Math.round(interactions * 0.24)
    const comments = Math.round(interactions * 0.09)
    const shares = Math.max(0, interactions - likes - collects - comments)
    const fansGain = Math.round(views * (0.0008 + random() * 0.0026))
    const item = {
      title,
      date: isoDaysAgo(days[index] ?? index * 3),
      read: views,
      plays: views,
      likes,
      collects,
      comments,
      shares,
      fansGain,
      cover: null,
      coverAssetId: '',
      coverProductName: index % 3 === 0 ? '20 寸铝框登机箱' : ''
    }
    if (platform === 'xhs') {
      item.ctr = `${(base.ctr[0] + random() * (base.ctr[1] - base.ctr[0])).toFixed(1)}%`
    }
    if (platform === 'douyin') {
      item.finish = `${(base.finish[0] + random() * (base.finish[1] - base.finish[0])).toFixed(1)}%`
    }
    return item
  })
}

export function buildDemoFeeds() {
  const random = mulberry32(20261203)
  const collectedAt = new Date().toISOString()
  return {
    xhs: {
      platform: { id: 'xhs', name: '小红书' },
      account: { nickname: '示例账号', fans: 12840 },
      contents: buildContents('xhs', random),
      collectedAt,
      syncing: false
    },
    douyin: {
      platform: { id: 'douyin', name: '抖音' },
      account: { nickname: '示例账号', fans: 42600 },
      contents: buildContents('douyin', random),
      collectedAt,
      syncing: false
    },
    wechat: {
      platform: { id: 'wechat', name: '公众号' },
      account: { nickname: '示例账号', fans: 3160 },
      contents: buildContents('wechat', random),
      collectedAt,
      syncing: false
    }
  }
}

