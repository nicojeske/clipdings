// PROTOTYPE, throwaway (#98). Answers what the Watch page asks for, from media/<id>/.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const MEDIA = path.join(path.dirname(fileURLToPath(import.meta.url)), 'media')
const NAMES = ['game', 'mic', 'voice', 'other']
const clip = (id) => {
  try {
    return JSON.parse(fs.readFileSync(path.join(MEDIA, path.basename(id), 'clip.json'), 'utf8'))
  } catch {
    return null
  }
}
const json = (res, body, status = 200) => {
  res.statusCode = status
  res.setHeader('Content-Type', 'application/json')
  res.end(JSON.stringify(body))
}
const sendFile = (req, res, file, type) => {
  if (!fs.existsSync(file)) return json(res, { error: 'not found' }, 404)
  const { size } = fs.statSync(file)
  const m = /bytes=(\d+)-(\d*)/.exec(req.headers.range || '')
  const start = m ? Number(m[1]) : 0
  const end = m && m[2] ? Math.min(Number(m[2]), size - 1) : size - 1
  res.writeHead(m ? 206 : 200, {
    'Content-Type': type,
    'Accept-Ranges': 'bytes',
    'Content-Length': end - start + 1,
    'Cache-Control': 'no-cache',
    ...(m && { 'Content-Range': `bytes ${start}-${end}/${size}` }),
  })
  fs.createReadStream(file, { start, end }).on('error', () => res.destroy()).pipe(res)
}

const handle = (req, res, next) => {
  const url = new URL(req.url, 'http://x')
  const p = url.pathname
  if (!p.startsWith('/api/')) return next()
  if (p === '/api/config') return json(res, { autoplay: true })
  if (p === '/api/loggedin') return json(res, { authenticated: false, login_allowed: true })
  let m
  if ((m = /^\/api\/video\/details\/(.+)$/.exec(p))) {
    const c = clip(m[1])
    if (!c) return json(res, {}, 404)
    return json(res, {
      video_id: m[1],
      extension: '.mp4',
      recorded_at: '2026-12-27T21:14:00',
      info: { title: c.title, duration: c.duration, width: c.width, height: c.height, has_480p: c.has480 },
    })
  }
  if (/\/views$/.test(p)) return json(res, 12)
  if (/^\/api\/videos\/.+\/game$/.test(p)) return json(res, null)
  const id = url.searchParams.get('id')
  if (p === '/api/video' && id) {
    const q = url.searchParams.get('quality') === '480p' ? 'video-480p.mp4' : 'video.mp4'
    return sendFile(req, res, path.join(MEDIA, path.basename(id), q), 'video/mp4')
  }
  if (p === '/api/video/poster') return sendFile(req, res, path.join(MEDIA, path.basename(id), 'poster.jpg'), 'image/jpeg')
  // What the real route would answer: which Tracks there are, and which of them are silent.
  if ((m = /^\/api\/video\/([^/]+)\/tracks$/.exec(p))) return json(res, { tracks: clip(m[1])?.tracks ?? [] })
  if ((m = /^\/api\/video\/([^/]+)\/tracks\/(\w+)$/.exec(p)) && NAMES.includes(m[2])) {
    const c = clip(m[1])
    if (c?.broken) return json(res, { error: 'no such Track' }, 404)
    // "Made on first use": the first viewer waits for the server.
    const wait = Number(url.searchParams.get('wait')) || 0
    return setTimeout(() => sendFile(req, res, path.join(MEDIA, path.basename(m[1]), `${m[2]}.m4a`), 'audio/mp4'), wait)
  }
  return json(res, {})
}

export default () => ({ name: 'track-volumes-mock', configureServer: (s) => void s.middlewares.use(handle) })
