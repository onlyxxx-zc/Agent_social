import { nextTick, onBeforeUnmount, watch } from 'vue'

const FOCUSABLE = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled]):not([type="hidden"])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])'
].join(',')

/**
 * Modal/drawer behavior in one place:
 * - moves focus into the dialog
 * - traps Tab / Shift+Tab inside
 * - closes on Escape
 * - locks body scroll
 * - restores focus to the trigger on close
 */
export function useOverlay(isOpen, containerRef, onClose) {
  let lastFocused = null
  let previousOverflow = ''

  function focusableNodes() {
    const root = containerRef.value
    if (!root) return []
    return Array.from(root.querySelectorAll(FOCUSABLE)).filter(
      (el) => el.offsetWidth > 0 || el.offsetHeight > 0 || el === document.activeElement
    )
  }

  function handleKeydown(event) {
    if (event.key === 'Escape') {
      event.stopPropagation()
      onClose?.()
      return
    }
    if (event.key !== 'Tab') return
    const nodes = focusableNodes()
    if (!nodes.length) {
      event.preventDefault()
      return
    }
    const first = nodes[0]
    const last = nodes[nodes.length - 1]
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first.focus()
    }
  }

  function activate() {
    lastFocused = document.activeElement
    previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    document.addEventListener('keydown', handleKeydown, true)
    nextTick(() => {
      const nodes = focusableNodes()
      const preferred = containerRef.value?.querySelector('[data-autofocus]')
      ;(preferred || nodes[0] || containerRef.value)?.focus?.()
    })
  }

  function deactivate() {
    document.removeEventListener('keydown', handleKeydown, true)
    document.body.style.overflow = previousOverflow
    if (lastFocused && typeof lastFocused.focus === 'function') lastFocused.focus()
    lastFocused = null
  }

  watch(
    isOpen,
    (open) => {
      if (open) activate()
      else deactivate()
    },
    { immediate: true }
  )

  onBeforeUnmount(() => {
    document.removeEventListener('keydown', handleKeydown, true)
    document.body.style.overflow = previousOverflow
  })
}
