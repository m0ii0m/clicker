import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  // En dev, l'API est servie sur la même origine que le front (comme avec nginx en prod)
  server: {
    proxy: {
      '/api': 'http://localhost:5000'
    }
  }
})
