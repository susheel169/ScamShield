import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('..', import.meta.url))

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, root, ['SCAMSHIELD_FRONTEND_PORT', 'SCAMSHIELD_BACKEND_PORT'])
  const front = Number(env.SCAMSHIELD_FRONTEND_PORT || 5173)
  const back = Number(env.SCAMSHIELD_BACKEND_PORT || 8000)
  return {
    plugins: [react()],
    server: {
      host: 'localhost',
      port: front,
      strictPort: true,
      fs: {
        allow: [
          fileURLToPath(new URL('.', import.meta.url)),
          fileURLToPath(new URL('../shared', import.meta.url)),
        ],
      },
      proxy: { '/api': { target: 'http://127.0.0.1:' + back } },
      headers: {
        'Content-Security-Policy':
          "default-src 'self'; img-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self' ws://localhost:" +
          front +
          "; object-src 'none'; frame-ancestors 'none'; base-uri 'self'",
        'X-Content-Type-Options': 'nosniff',
        'Referrer-Policy': 'no-referrer',
      },
    },
  }
})
