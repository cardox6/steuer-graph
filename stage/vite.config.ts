import { defineConfig } from 'vite'

// The stage only ever talks to the steuer-graph API (never to Aura): /api/* is
// proxied to it, WebSocket included.
declare const process: { env: Record<string, string | undefined> }
export default defineConfig({
  server: {
    port: 5173,
    proxy: {
      '/api': {
        // STAGE_API points the stage at another API port (e.g. a second checkout).
        target: process.env.STAGE_API ?? 'http://127.0.0.1:8000',
        ws: true,
        rewrite: (p) => p.replace(/^\/api/, ''),
      },
    },
  },
})
