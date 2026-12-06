/** Shared product constants — keep labels in one place so every view agrees. */

export const STEP_ITEMS = ['选择产品', '选择选题', '审核文案', '审核配图', '完成']

export const STYLE_OPTIONS = [
  { id: 'xiaohongshu', label: '小红书', short: '小红书', description: '短标题 · 口语种草 · 3:4 竖版图' },
  { id: 'douyin', label: '抖音', short: '抖音', description: '短句强节奏 · 竖版视觉图文' },
  { id: 'wechat', label: '微信公众号', short: '公众号', description: '列表长标题 · 深度推文 · 多图排版' }
]

export const STYLE_STEPS = {
  xiaohongshu: [
    { title: '选择发布平台与产品', hint: '先确定目标平台，再输入或从产品资料库选择商品。' },
    { title: '选一个有转化力的标题', hint: '点选最贴合卖点的候选标题，确认后立即撰写正文。' },
    { title: '审阅这版种草文案', hint: '左侧通读正文，右侧可直接通过或填写修改意见让模型重写。' },
    { title: '审阅这组笔记配图', hint: '确认整组画面风格与商品一致性，单张生成图支持定向重画。' },
    { title: '笔记发布与数据追踪', hint: '可核对最终排版、提交发布、导出 HTML 或回收平台表现数据。' }
  ],
  douyin: [
    { title: '选择发布平台与产品', hint: '先确定目标平台，再输入或从产品资料库选择商品。' },
    { title: '选一个高完播短标题', hint: '点选候选标题，确认后生成抖音节奏化图文。' },
    { title: '审阅抖音图文文案', hint: '确认短句节奏与卖点表达，支持填写意见快速重写。' },
    { title: '审阅抖音竖版配图', hint: '检查整组画面，通过后即可发布到抖音。' },
    { title: '抖音图文发布结果', hint: '查看发布状态与平台数据，或导出离线 HTML 备份。' }
  ],
  wechat: [
    { title: '选择发布平台与产品', hint: '先确定目标平台，再输入或从产品资料库选择商品。' },
    { title: '选一个适合订阅号列表的标题', hint: '点选候选标题，确认后生成结构化公众号推文。' },
    { title: '审阅公众号长文', hint: '核对段落层次与产品参数，支持按意见定向润色。' },
    { title: '审阅封面与文内配图', hint: '确认封面与内文配图，通过后推送至公众号草稿或发表。' },
    { title: '公众号推文发布结果', hint: '认证号支持接口直接提交，否则将展示管理员扫码确认。' }
  ]
}

export const DONE_LABELS = {
  xiaohongshu: '笔记已完成',
  douyin: '图文已完成',
  wechat: '推文已完成'
}

export const PREVIEW_KICKERS = {
  xiaohongshu: '小红书笔记预览',
  douyin: '抖音图文预览',
  wechat: '公众号推文预览'
}

export const HISTORY_TABS = [
  { id: 'xiaohongshu', label: '小红书' },
  { id: 'douyin', label: '抖音' },
  { id: 'wechat', label: '公众号' }
]

export const NODE_NAMES = {
  plan_topics: '选题规划',
  write_draft: '文案写作',
  extract_visuals: '提取配图要点',
  generate_images: '生成配图',
  retrieve_product: '读取产品介绍',
  match_assets: '匹配商品图',
  compose_images: '整理配图',
  regenerate_image: '重画配图',
  publish: '发布到平台'
}

export const PLATFORMS = [
  { id: 'xhs', canonical: 'xiaohongshu', name: '小红书', viewLabel: '阅读', color: '#f0354a' },
  { id: 'douyin', canonical: 'douyin', name: '抖音', viewLabel: '播放', color: '#1a1d24' },
  { id: 'wechat', canonical: 'wechat', name: '公众号', viewLabel: '阅读', color: '#0da35b' }
]

export const OPS_TABS = [
  { id: 'overview', label: '总览' },
  { id: 'contents', label: '内容表现' },
  { id: 'accounts', label: '账号与粉丝' },
  { id: 'review', label: '周期复盘' }
]

export const CONFIG_TABS = [
  { id: 'accounts', label: '平台账号' },
  { id: 'models', label: '模型与配图' },
  { id: 'publish', label: '知识库与发布' }
]

export function normalizeStyle(value) {
  return STYLE_OPTIONS.some((item) => item.id === value) ? value : 'xiaohongshu'
}

export function styleLabel(value) {
  const id = normalizeStyle(value)
  return STYLE_OPTIONS.find((item) => item.id === id).label
}
