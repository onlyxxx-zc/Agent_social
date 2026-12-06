import { reactive } from 'vue'

let seed = 0
const timers = new Map()

export const toastState = reactive({ items: [] })

/**
 * Show a transient message. Max 3 visible at once so the screen never floods.
 * @param {string} message
 * @param {'info'|'success'|'error'} type
 * @param {number} duration ms
 */
export function showToast(message, type = 'info', duration = 3200) {
  if (!message) return
  const id = ++seed
  toastState.items.push({ id, message: String(message), type })
  if (toastState.items.length > 3) {
    const removed = toastState.items.shift()
    clearTimeout(timers.get(removed.id))
    timers.delete(removed.id)
  }
  const timer = window.setTimeout(() => dismissToast(id), duration)
  timers.set(id, timer)
  return id
}

export function dismissToast(id) {
  const index = toastState.items.findIndex((item) => item.id === id)
  if (index >= 0) toastState.items.splice(index, 1)
  const timer = timers.get(id)
  if (timer) {
    clearTimeout(timer)
    timers.delete(id)
  }
}

export const toast = {
  show: showToast,
  info: (message, duration) => showToast(message, 'info', duration),
  success: (message, duration) => showToast(message, 'success', duration),
  error: (message, duration) => showToast(message, 'error', duration)
}
