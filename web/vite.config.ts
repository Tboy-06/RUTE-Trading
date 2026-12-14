import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'

const here = (p: string) => fileURLToPath(new URL(p, import.meta.url))

// RUTE's Python server serves the built files from ../static, so running RUTE never needs Node.
// `npm run dev` serves the pages here and sends /api to a RUTE running on port 8080.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: '../static',
    emptyOutDir: true,
    rollupOptions: {
      input: { app: here('./index.html'), login: here('./login.html') },
    },
  },
  server: { proxy: { '/api': 'http://127.0.0.1:8080' } },
})
