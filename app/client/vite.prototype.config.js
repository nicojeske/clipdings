// PROTOTYPE, throwaway (wayfinder ticket #98). Never merge.
// The real Watch page on a mock server, no Fireshare backend: npm run prototype
import { defineConfig } from 'vite'
import base from './vite.config.js'
import mockServer from './prototype-track-volumes/mockServer.js'

export default defineConfig({
  ...base,
  plugins: [mockServer(), ...base.plugins],
  server: { host: '0.0.0.0', port: 3098, strictPort: true },
  cacheDir: '/var/tmp/fireshare-prototype-vite',
})
