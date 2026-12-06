import { createRouter, createWebHistory } from 'vue-router'
import { auth } from './stores/auth'

const routes = [
  { path: '/', redirect: '/studio' },
  {
    path: '/login',
    name: 'login',
    component: () => import('./views/AuthView.vue'),
    meta: { public: true, title: '登录' }
  },
  {
    path: '/login-browser',
    name: 'login-browser',
    component: () => import('./views/DouyinLoginBrowserView.vue'),
    meta: { public: true, title: '抖音安全登录窗口' }
  },
  {
    path: '/studio',
    name: 'studio',
    component: () => import('./views/StudioView.vue'),
    meta: { title: '内容创作' }
  },
  {
    path: '/ops',
    name: 'ops',
    component: () => import('./views/OpsView.vue'),
    meta: { title: '运营数据' }
  },
  {
    path: '/library',
    name: 'library',
    component: () => import('./views/LibraryView.vue'),
    meta: { title: '产品资料' }
  },
  {
    path: '/config',
    name: 'config',
    component: () => import('./views/ConfigView.vue'),
    meta: { title: '系统配置' }
  },
  { path: '/:pathMatch(.*)*', redirect: '/studio' }
]

export const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior() {
    return { top: 0 }
  }
})

router.beforeEach((to) => {
  if (to.meta.public) {
    if (to.name === 'login' && auth.isAuthenticated) return { name: 'studio' }
    return true
  }
  if (!auth.isAuthenticated) {
    return { name: 'login', query: to.fullPath === '/studio' ? {} : { redirect: to.fullPath } }
  }
  return true
})

router.afterEach((to) => {
  document.title = to.meta.title ? `${to.meta.title} · 电商产品运营助手` : '电商产品运营助手'
})

export function installAuthWatcher() {
  window.addEventListener('auth:logout', () => {
    auth.clear()
    if (router.currentRoute.value.name !== 'login') {
      router.replace({ name: 'login' })
    }
  })
}
