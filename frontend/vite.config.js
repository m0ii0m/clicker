import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  // In dev, the API is served on the same origin as the frontend (as in production)
  server: {
    proxy: {
      '/api': 'http://localhost:5000'
    }
  }
})
