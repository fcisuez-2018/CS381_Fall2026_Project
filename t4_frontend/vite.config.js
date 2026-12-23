import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  // backend address
  const { SCPP_API_URL = 'http://127.0.0.1:5000' } = loadEnv(mode, process.cwd(), 'SCPP_')
  return {
    plugins: [react(), tailwindcss()],
    server: { proxy: { '/api': SCPP_API_URL } },
    // three.js is big but only loaded on the chimney page
    build: { chunkSizeWarningLimit: 1200 },
  }
})
