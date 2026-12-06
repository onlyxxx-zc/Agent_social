import { createApp } from 'vue'
import App from './App.vue'
import { installAuthWatcher, router } from './router'
import { auth } from './stores/auth'
import './styles/index.css'

async function bootstrap() {
  installAuthWatcher()
  await auth.bootstrap()

  const app = createApp(App)
  app.use(router)
  await router.isReady()
  app.mount('#app')
}

bootstrap()
