import { onBeforeUnmount, onMounted, ref } from 'vue'

/** Reactive media query with automatic listener cleanup. */
export function useMediaQuery(query) {
  const matches = ref(false)
  let mql = null

  function update(event) {
    matches.value = event.matches
  }

  onMounted(() => {
    mql = window.matchMedia(query)
    matches.value = mql.matches
    mql.addEventListener('change', update)
  })

  onBeforeUnmount(() => {
    mql?.removeEventListener('change', update)
  })

  return matches
}
