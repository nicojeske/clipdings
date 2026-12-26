// PROTOTYPE (fireshare-highlights #180), throwaway. Stands in for the server: `npm start` needs no
// Flask. Data with real names lives outside this repo, in LORE_PROTO_DIR.
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

const DIR = process.env.LORE_PROTO_DIR || path.join(os.homedir(), 'projects/fireshare-highlights/local/lore-trial/page')
const VIDEOS = path.join(os.homedir(), '.cache/fireshare-lib/videos')
const read = (name) => JSON.parse(fs.readFileSync(path.join(DIR, name), 'utf8'))

const sendFile = (req, res, file, type) => {
  if (!fs.existsSync(file)) return res.writeHead(404).end()
  const { size } = fs.statSync(file)
  const m = /bytes=(\d+)-(\d*)/.exec(req.headers.range || '')
  const start = m ? Number(m[1]) : 0
  const end = m && m[2] ? Number(m[2]) : size - 1
  res.writeHead(m ? 206 : 200, {
    'Content-Type': type,
    'Accept-Ranges': 'bytes',
    'Content-Length': end - start + 1,
    ...(m && { 'Content-Range': `bytes ${start}-${end}/${size}` }),
  })
  fs.createReadStream(file, { start, end }).on('error', () => res.end()).pipe(res)
}

const api = (url, lore, contexts) => {
  const p = url.pathname
  if (p === '/api/proto/lore') return lore
  if (p === '/api/loggedin')
    return { authenticated: true, admin: true, login_allowed: true, username: 'admin', name: 'admin', display_name: 'admin', has_password: true, permissions: [] }
  if (p === '/api/config' || p === '/api/admin/config') return { app_config: {}, ui_config: {}, integrations: {}, transcoding_status: {} }
  let m = /^\/api\/video\/details\/(\w+)$/.exec(p)
  if (m) {
    const c = lore.clips[m[1]]
    if (!c) return undefined
    return { video_id: m[1], extension: '.mp4', recorded_at: c.recorded_at, info: { title: c.title, duration: c.duration, width: 2580, height: 1080 } }
  }
  if (/\/views$/.test(p)) return 3
  m = /^\/api\/videos\/(\w+)\/game$/.exec(p)
  if (m) return lore.clips[m[1]]?.game ? { name: lore.clips[m[1]].game } : null
  m = /^\/api\/clips\/(\w+)\/(\w+)$/.exec(p)
  if (m && m[2] === 'context') return contexts[m[1]]
  if (m && m[2] === 'enrichment') return { status: 'done' }
  if (m && m[2] === 'speakers') return []
  if (/rules|games|folders|persons|warnings|tags/.test(p)) return []
  return {}
}

export default function loreMock() {
  return {
    name: 'proto-lore-mock',
    configureServer(server) {
      const lore = read('lore.json')
      const contexts = read('contexts.json')
      server.middlewares.use((req, res, next) => {
        if (!req.url.startsWith('/api/')) return next()
        const url = new URL(req.url, 'http://x')
        const id = (url.searchParams.get('id') || '').replace(/\W/g, '')
        if (url.pathname === '/api/video') return sendFile(req, res, path.join(VIDEOS, `${id}-preview.mp4`), 'video/mp4')
        if (url.pathname === '/api/video/poster') return sendFile(req, res, path.join(DIR, 'posters', `${id}.jpg`), 'image/jpeg')
        const body = api(url, lore, contexts)
        res.writeHead(body === undefined ? 404 : 200, { 'Content-Type': 'application/json' })
        return res.end(JSON.stringify(body === undefined ? {} : body))
      })
    },
  }
}
