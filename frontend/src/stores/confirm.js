import { reactive } from 'vue'

const defaultOptions = {
  title: '确认操作',
  description: '',
  confirmText: '确认',
  cancelText: '取消',
  tone: 'default',
  focusCancel: false
}

export const confirmState = reactive({
  open: false,
  options: { ...defaultOptions }
})

let resolver = null

/** Promise-based confirmation so callers can `if (await askConfirm(...))`. */
export function askConfirm(options = {}) {
  if (resolver) resolver(false)
  confirmState.options = { ...defaultOptions, ...options }
  confirmState.open = true
  return new Promise((resolve) => {
    resolver = resolve
  })
}

export function resolveConfirm(ok) {
  confirmState.open = false
  if (resolver) {
    resolver(Boolean(ok))
    resolver = null
  }
}
