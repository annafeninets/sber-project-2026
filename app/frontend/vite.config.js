import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const useMock = env.VITE_USE_MOCK === 'true'

  return {
    plugins: [vue()],
    server: {
      proxy: useMock
        ? undefined
        : {
            '/api': {
              target: env.BACKEND_URL || 'http://localhost:8000',
              changeOrigin: true,
              rewrite: (path) => path.replace(/^\/api/, ''),
              headers: env.BACKEND_API_KEY
                ? { 'X-API-Key': env.BACKEND_API_KEY }
                : undefined,
            },
          },
    },
  }
})
