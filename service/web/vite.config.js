import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

const proxy = {
  '/api/assistant': { target: process.env.ASSISTANT_PROXY_TARGET || 'http://localhost:8010' },
  '/api': { target: process.env.SERVER_PROXY_TARGET || 'http://localhost:8080' },
}
export default defineConfig({
  plugins: [vue()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: { proxy },
  preview: { proxy },
})
