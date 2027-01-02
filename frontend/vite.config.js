import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const target = env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000'
  const wsTarget = target.replace(/^http/i, 'ws')
  return {
    plugins: [vue()],
    build: {
      outDir: '../static',
      emptyOutDir: true,
    },
    test: {
      environment: 'jsdom',
      globals: true,
      include: ['tests/**/*.test.js'],
    },
    server: {
      port: 5173,
      host: '0.0.0.0',
      proxy: {
        '/api': { target, changeOrigin: true, secure: false, timeout: 30000 },
        '/video': { target, changeOrigin: true, secure: false, timeout: 30000 },
        '/screenshots': { target, changeOrigin: true, secure: false, timeout: 30000 },
        '/ws': { target: wsTarget, ws: true, timeout: 30000 },
      },
    },
  }
})
