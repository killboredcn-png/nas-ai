import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { readFileSync } from 'fs'
import { resolve, dirname } from 'path'
import { fileURLToPath } from 'url'

const __dirname = dirname(fileURLToPath(import.meta.url))
const version = JSON.parse(readFileSync(resolve(__dirname, '../version.json'), 'utf-8')).version

// https://vite.dev/config/
export default defineConfig({
  define: {
    __APP_VERSION__: JSON.stringify(version),
  },
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:18123',
        changeOrigin: true,
      },
      '/socket.io': {
        target: 'http://localhost:18123',
        changeOrigin: true,
        ws: true,
      },
      '/uploads': {
        target: 'http://localhost:18123',
        changeOrigin: true,
      }
    }
  },
  // 复制资源到构建目录
  publicDir: 'public',
})
