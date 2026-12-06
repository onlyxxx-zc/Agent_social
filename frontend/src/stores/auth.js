import { reactive } from 'vue'
import { getCurrentUser, login as apiLogin, register as apiRegister } from '@/api'
import { getToken, removeToken, setToken } from '@/api/client'

export const auth = reactive({
  user: null,
  ready: false,
  loading: false,

  get isAuthenticated() {
    return Boolean(this.user)
  },

  get displayName() {
    return this.user?.username || '运营者'
  },

  get initial() {
    return (this.user?.username || 'U').slice(0, 1).toUpperCase()
  },

  /** Restore the session before the first render so guards never flash. */
  async bootstrap() {
    if (this.ready) return
    if (!getToken()) {
      this.ready = true
      return
    }
    try {
      this.user = await getCurrentUser()
    } catch {
      removeToken()
      this.user = null
    } finally {
      this.ready = true
    }
  },

  async signIn(username, password) {
    this.loading = true
    try {
      const data = await apiLogin(username, password)
      if (data.access_token) setToken(data.access_token)
      this.user = data.user || (await getCurrentUser())
      return data
    } finally {
      this.loading = false
    }
  },

  async signUp(username, password) {
    this.loading = true
    try {
      await apiRegister(username, password)
      const data = await apiLogin(username, password)
      if (data.access_token) setToken(data.access_token)
      this.user = data.user || (await getCurrentUser())
      return data
    } finally {
      this.loading = false
    }
  },

  signOut() {
    removeToken()
    this.user = null
  },

  clear() {
    removeToken()
    this.user = null
  }
})
