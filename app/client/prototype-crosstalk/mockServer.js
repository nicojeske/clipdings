// PROTOTYPE, throwaway (#100). Answers what the Watch page and the editor ask for, from media/<id>/. Edits live in memory.
import fs from 'node:fs'
import path from 'node:path'
import { buildTurns } from '../src/components/enrichment/correctionModel.js'

const MEDIA = path.resolve('prototype-crosstalk/media')
const edits = new Map() // clip id -> {id, revision, words, persons}
const reviewed = new Set()
const dirOf = (id) => path.join(MEDIA, path.basename(id).replace(/-mix$/, ''))
const json = (res, body, status = 200) => {
  res.statusCode = status
  res.setHeader('Content-Type', 'application/json')
  res.end(JSON.stringify(body))
}
const context = (id) => {
  const ctx = JSON.parse(fs.readFileSync(path.join(dirOf(id), /-mix$/.test(id) ? 'context-mix.json' : 'context.json'), 'utf8'))
  const e = edits.get(id)
  if (e) {
    const people = ctx.transcript.speakers
    const labels = [...new Set([...e.words.map((w) => w.speaker), ...Object.keys(e.persons)])]
    ctx.transcript = {
      ...ctx.transcript,
      words: e.words,
      turns: buildTurns(e.words).map((t) => ({ speaker: t.speaker, start: t.start, end: t.end, text: t.words.map((w) => w.text).join(' ') })),
      speakers: labels.map((label) => {
        const p = people.find((s) => s.person_id === e.persons[label])
        return { label, name: p ? p.name : null, person_id: p ? p.person_id : null, status: p ? 'confirmed' : 'anonymous', score: null, has_voice: people.some((s) => s.label === label) }
      }),
      correction: { id: e.id, revision: e.revision },
    }
  }
  ctx.review = { state: reviewed.has(id) ? 'reviewed' : 'awaiting_review' }
  return ctx
}
const sendFile = (req, res, file, type) => {
  if (!fs.existsSync(file)) return json(res, { error: 'not found' }, 404)
  const { size } = fs.statSync(file)
  const m = /bytes=(\d+)-(\d*)/.exec(req.headers.range || '')
  const start = m ? Number(m[1]) : 0
  const end = m && m[2] ? Math.min(Number(m[2]), size - 1) : size - 1
  res.writeHead(m ? 206 : 200, { 'Content-Type': type, 'Accept-Ranges': 'bytes', 'Content-Length': end - start + 1, 'Cache-Control': 'no-cache', ...(m && { 'Content-Range': `bytes ${start}-${end}/${size}` }) })
  fs.createReadStream(file, { start, end }).on('error', () => res.destroy()).pipe(res)
}
const body = async (req) => {
  let s = ''
  for await (const c of req) s += c
  return s ? JSON.parse(s) : {}
}

const handle = async (req, res, next) => {
  const url = new URL(req.url, 'http://x')
  const p = url.pathname
  if (!p.startsWith('/api/')) return next()
  const reviewer = /[?&]role=reviewer/.test(req.headers.referer || '')
  if (p === '/api/config') return json(res, { autoplay: false })
  if (p === '/api/loggedin') return json(res, { authenticated: true, admin: false, login_allowed: true })
  let m
  if ((m = /^\/api\/video\/details\/(.+)$/.exec(p))) {
    if (!fs.existsSync(dirOf(m[1]))) return json(res, {}, 404)
    const c = context(m[1]).clip
    return json(res, { video_id: m[1], extension: '.mp4', recorded_at: '2026-12-27T21:14:00', info: { title: c.title, duration: c.duration, width: 960, height: 540 } })
  }
  if (/\/views$/.test(p)) return json(res, 12)
  if (/^\/api\/videos\/.+\/game$/.test(p)) return json(res, null)
  const id = url.searchParams.get('id')
  if (p === '/api/video' && id) return sendFile(req, res, path.join(dirOf(id), 'video.mp4'), 'video/mp4')
  if (p === '/api/video/audio') return sendFile(req, res, path.join(dirOf(id), 'mix.wav'), 'audio/wav')
  if (p === '/api/video/poster') return sendFile(req, res, path.join(dirOf(id), 'poster.jpg'), 'image/jpeg')
  if ((m = /^\/api\/clips\/([^/]+)\/(.+)$/.exec(p))) {
    const [, clip, what] = m
    if (what === 'context') return json(res, context(clip))
    if (what === 'enrichment') return json(res, { status: 'done', can_edit: reviewer, can_review: reviewer })
    if (what === 'speakers') {
      const all = context(clip.replace(/-mix$/, '')).transcript.speakers
      return json(res, { speakers: context(clip).transcript.speakers, persons: all.filter((s) => s.person_id).map((s) => ({ id: s.person_id, name: s.name })) })
    }
    if (what === 'reviewing') return json(res, { reported: true, reviewing: [] })
    if (what === 'reviewed') {
      req.method === 'DELETE' ? reviewed.delete(clip) : reviewed.add(clip)
      return json(res, context(clip).review)
    }
    if (what === 'correction') {
      if (req.method === 'DELETE') {
        edits.delete(clip)
        reviewed.delete(clip)
        return json(res, {})
      }
      const b = await body(req)
      const base = context(clip).transcript.speakers
      const kept = Object.fromEntries(base.filter((s) => !(s.label in b.persons) && b.words.some((w) => w.speaker === s.label)).map((s) => [s.label, s.person_id]))
      const e = { id: 1, revision: (edits.get(clip)?.revision || 0) + 1, words: b.words, persons: { ...kept, ...b.persons } }
      edits.set(clip, e)
      return json(res, { id: e.id, revision: e.revision, kept_persons: kept, saved_at: new Date().toISOString() })
    }
  }
  return json(res, {})
}

export default () => ({ name: 'crosstalk-mock', configureServer: (s) => void s.middlewares.use((q, r, n) => handle(q, r, n).catch((e) => json(r, { error: String(e) }, 500))) })
