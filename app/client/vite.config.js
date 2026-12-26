import { defineConfig, transformWithEsbuild } from 'vite'
import react from '@vitejs/plugin-react'
import loreMock from './proto-lore-mock'

export default defineConfig({
  plugins: [
    loreMock(),
    {
      name: 'treat-js-files-as-jsx',
      async transform(code, id) {
        if (!id.match(/src\/.*\.js$/)) return null
        return transformWithEsbuild(code, id, { loader: 'jsx' })
      },
    },
    react(),
  ],
  build: {
    outDir: 'build',
  },
  server: {
    host: '127.0.0.1',
    port: 3180,
    strictPort: true,
    // node_modules is a link to the main checkout's here
    fs: { strict: false },
    proxy: {
      '/api': 'http://127.0.0.1:3001',
      '^/w/': 'http://127.0.0.1:3001',
      '^/i/': 'http://127.0.0.1:3001',
      // Profile share links render Open Graph metadata server-side, same as /w/ and /i/.
      '^/u/': 'http://127.0.0.1:3001',
    },
  },
  optimizeDeps: {
    esbuildOptions: {
      loader: {
        '.js': 'jsx',
      },
    },
  },
  define: {
    'import.meta.env.VITE_VERSION': JSON.stringify(process.env.npm_package_version),
    'import.meta.env.VITE_NAME': JSON.stringify(process.env.npm_package_name),
  },
})
