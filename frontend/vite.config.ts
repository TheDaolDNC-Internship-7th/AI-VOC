import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// http://localhost:3000 — /api 요청은 FastAPI 백엔드(8000)로 전달
const API = process.env.API_URL ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: { port: 3000, proxy: { '/api': { target: API, changeOrigin: true } } },
  preview: { port: 3000, proxy: { '/api': { target: API, changeOrigin: true } } },
})
