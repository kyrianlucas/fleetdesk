import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

// The dev server forwards ("proxies") /api and /ws to Django. To the browser,
// the app and the API live at the same address (localhost:5173), so we need
// no CORS setup, and the WebSocket origin check on the server is happy.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const backend = env.BACKEND_URL || 'http://localhost:8000'

  return {
    plugins: [vue()],
    server: {
      host: env.VITE_HOST || 'localhost', // 0.0.0.0 inside Docker
      port: 5173,
      strictPort: true,
      // Docker on Windows doesn't pass file-change events into containers: poll instead.
      watch: env.VITE_POLLING === 'true' ? { usePolling: true, interval: 300 } : undefined,
      proxy: {
        '/api': { target: backend },
        '/ws': { target: backend, ws: true },
      },
    },
    test: {
      environment: 'jsdom',
      include: ['tests/**/*.test.js'],
    },
  }
})
