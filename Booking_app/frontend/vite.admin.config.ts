import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Trang Quản trị (Admin) — cổng 5174, ĐỘC LẬP với trang Đặt vé.
// Truy cập http://localhost:5174/ là vào thẳng admin.html.
// Build riêng vào thư mục dist-admin, chỉ gồm admin.html.
export default defineConfig({
  plugins: [
    react(),
    {
      name: 'admin-root',
      configureServer(server) {
        server.middlewares.use((req, _res, next) => {
          if (req.url === '/' || req.url === '/index.html') req.url = '/admin.html'
          next()
        })
      },
    },
  ],
  server: { port: 5174 },
  build: {
    outDir: 'dist-admin',
    rollupOptions: {
      input: { admin: 'admin.html' },
    },
  },
})
