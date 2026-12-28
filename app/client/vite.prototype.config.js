// PROTOTYPE, throwaway (wayfinder ticket #100). Never merge.
// The real Watch page and transcript editor on a mock server, no Fireshare backend: npm run prototype
import { defineConfig } from 'vite'
import base from './vite.config.js'
import mockServer from './prototype-crosstalk/mockServer.js'

export default defineConfig({
  ...base,
  plugins: [mockServer(), ...base.plugins],
  server: { host: '0.0.0.0', port: 3100, strictPort: true },
  cacheDir: '/var/tmp/fireshare-prototype-crosstalk-vite',
})
