import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Trang Đặt vé (Passenger) — cổng 5173, ĐỘC LẬP với Admin.
// Chỉ build index.html; không tham chiếu admin.html.
// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: { port: 5173 },
  build: {
    outDir: 'dist',
    rollupOptions: {
      input: { main: 'index.html' },
    },
  },
})
