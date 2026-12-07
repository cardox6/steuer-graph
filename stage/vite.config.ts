import { defineConfig } from 'vite'

// The stage only ever talks to the steuer-graph API (never to Aura): /api/* is
// proxied to it, WebSocket included.
export default defineConfig({
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        ws: true,
        rewrite: (p) => p.replace(/^\/api/, ''),
      },
    },
  },
})
