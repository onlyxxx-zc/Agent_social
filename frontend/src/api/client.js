import axios from 'axios'

const API_BASE = import.meta.env.VITE_API_BASE || '/api/v1'
const ROOT_API_BASE = API_BASE.replace(/\/v1\/?$/, '') || '/api'

export const TOKEN_KEY = 'token'

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export function setToken(token) {
  try {
    localStorage.setItem(TOKEN_KEY, token)
  } catch {
    /* storage may be disabled */
  }
}

export function removeToken() {
  try {
    localStorage.removeItem(TOKEN_KEY)
  } catch {
    /* ignore */
  }
}

function attachInterceptors(client) {
  client.interceptors.request.use((config) => {
    const token = getToken()
    if (token) config.headers.Authorization = `Bearer ${token}`
    return config
  })

  client.interceptors.response.use(
    (response) => response,
    (error) => {
      if (error.response?.status === 401) {
        removeToken()
        window.dispatchEvent(new CustomEvent('auth:logout'))
      }
      return Promise.reject(error)
    }
  )
}

export const api = axios.create({
  baseURL: API_BASE,
  timeout: 120000
})

export const rootApi = axios.create({
  baseURL: ROOT_API_BASE,
  timeout: 120000
})

attachInterceptors(api)
attachInterceptors(rootApi)

/** One consistent, human error message for every catch block. */
export function apiErrorMessage(error, fallback = '请求失败，请稍后重试') {
  if (!error) return fallback
  const status = error.response?.status
  const detail = error.response?.data?.detail
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail) && detail.length) {
    return detail.map((item) => item.msg || String(item)).join('；')
  }
  if (error.code === 'ECONNABORTED') return '请求超时，请检查网络后重试'
  if (status === 401) return '登录状态已失效，请重新登录'
  if (status === 403) return '没有权限执行该操作'
  if (status === 404) return '请求的资源不存在'
  if (status >= 500) return '服务暂时不可用，请稍后重试'
  if (status >= 400) return '请求参数有误，请检查后重试'
  if (error.message === 'Network Error') return '网络连接失败，请检查网络或服务状态'
  return error.message || fallback
}
