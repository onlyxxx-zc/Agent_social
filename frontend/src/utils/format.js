/** Formatting helpers shared by the studio and the ops dashboard. */

export function formatNumber(value) {
  const val = Number(value) || 0
  if (Math.abs(val) >= 10000) return `${(val / 10000).toFixed(1)}w`
  return val.toLocaleString('zh-CN')
}

export function formatRate(value, digits = 1) {
  return `${(Number(value) || 0).toFixed(digits)}%`
}

export function formatDuration(ms) {
  if (!ms) return '0ms'
  if (ms < 1000) return `${Math.round(ms)}ms`
  return `${(ms / 1000).toFixed(2)}s`
}

export function formatWhen(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false
  })
}

export function formatShortDate(dateStr) {
  if (!dateStr) return '未知日期'
  const parts = String(dateStr).split('-')
  if (parts.length === 3) return `${parts[1]}/${parts[2]}`
  return dateStr
}

export function formatCollectedTime(iso) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return String(iso)
  const now = new Date()
  const sameDay = date.toDateString() === now.toDateString()
  const hm = date.toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false
  })
  return sameDay ? `今天 ${hm}` : `${date.getMonth() + 1}/${date.getDate()} ${hm}`
}

export function escapeHtml(text) {
  return String(text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

/** Compact number for chart axes: 1.2w / 3.4k */
export function formatCompact(value) {
  const val = Number(value) || 0
  if (Math.abs(val) >= 10000) return `${(val / 10000).toFixed(1)}w`
  if (Math.abs(val) >= 1000) return `${(val / 1000).toFixed(1)}k`
  return String(Math.round(val))
}
