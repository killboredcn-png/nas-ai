import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 18123,
    proxy: {
      '/api': {
        target: 'http://localhost:18123',
        changeOrigin: true,
      },
      '/socket.io': {
        target: 'http://localhost:18123',
        changeOrigin: true,
        ws: true,
      }
    }
  },
  // 复制资源到构建目录
  publicDir: 'public',
})
