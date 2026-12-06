import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const base = process.env.VITE_BASE || '/'
const port = Number(process.env.VITE_PORT || 3011)
const proxyTarget = process.env.VITE_PROXY_TARGET || 'http://localhost:8000'

export default defineConfig({
  base,
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url))
    }
  },
  server: {
    port,
    strictPort: true,
    host: '127.0.0.1',
    origin: process.env.VITE_ORIGIN || undefined,
    proxy: {
      '/api': { target: proxyTarget, changeOrigin: true },
      '/static': { target: proxyTarget, changeOrigin: true }
    }
  },
  build: {
    target: 'esnext',
    cssCodeSplit: true,
    sourcemap: false,
    chunkSizeWarningLimit: 600,
    reportCompressedSize: false,
    rollupOptions: {
      output: {
        manualChunks: {
          vue: ['vue', 'vue-router'],
          http: ['axios']
        }
      }
    }
  }
})
