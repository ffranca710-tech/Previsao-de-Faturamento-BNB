import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const API = process.env.DRP_API ?? 'http://127.0.0.1:8000'
const rotasApi = ['/auth', '/usuarios', '/empresas', '/profissionais', '/demonstrativos', '/documentos',
  '/calculo', '/historico', '/saude']

// Em produção a própria API serve estas telas em /app (ver backend/app/main.py).
export default defineConfig({
  base: '/app/',
  plugins: [react()],
  server: { proxy: Object.fromEntries(rotasApi.map((r) => [r, API])) },
})
