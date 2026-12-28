// PROTOTYPE, throwaway (wayfinder ticket #98). Never merge.
// Plays a Clip's Tracks as Web Audio buffers beside the muted video, which is the clock.
// One module-level store, so that the player, the page below it and the prototype's bar see the same.
import { useSyncExternalStore } from 'react'

export const TRACKS = [
  { key: 'game', name: 'Game' },
  { key: 'mic', name: 'Mic' },
  { key: 'voice', name: 'Voice' },
  { key: 'other', name: 'Other' },
]
export const FULL = { game: 100, mic: 100, voice: 100, other: 100 }
export const isMix = (v) => TRACKS.every(({ key }) => v[key] === 100)
/** SteamReplay's law: 50 % sounds alike in both. */
export const trackGain = (percent) => (percent / 100) ** 2

const LATE_S = 0.03 // put right from here on
const real = (prop) => Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, prop)

let state = {
  id: null,
  tracks: [], // [{name, silent}], empty for a Clip without Tracks
  phase: 'idle', // idle | loading | ready | failed
  progress: 0,
  volumes: FULL,
  rate: 1,
  mixAtRate: false, // the Mix plays because of the speed
  stats: {},
}
const listeners = new Set()
const set = (patch) => {
  state = { ...state, ...patch }
  listeners.forEach((l) => l())
}
export const getState = () => state
export const useTracks = () =>
  useSyncExternalStore(
    (l) => (listeners.add(l), () => listeners.delete(l)),
    () => state,
  )

// The bar's switches. They live in the URL, so a phone gets the same with the same link.
export const knobs = () => {
  const q = new URLSearchParams(window.location.search)
  return {
    speed: q.get('speed') || 'pitch', // pitch | mix
    silent: q.get('silent') || 'dim', // dim | hide
    remember: q.get('remember') || 'no', // no | all
    names: q.get('names') || 'tracks', // tracks | people
    wait: Number(q.get('wait')) || 0, // ms the server needs per Track
    nudge: Number(q.get('nudge')) || 0, // ms the sound is moved, + is later
  }
}
const REMEMBER = 'PROTOTYPE-track-volumes-wipe-me'

let video = null
let ctx = null
let master = null
let nodes = {} // key -> { buffer, gain, analyser }
let sources = [] // playing AudioBufferSourceNodes
let anchor = null // { when, offset, rate }: context time `when` plays `offset`
let frame = null // the last video frame: { at (performance.now() ms), t }
let offs = []
let settledAt = 0
let fixes = 0
let virtual = null // what the volume slider and mute button see while the Tracks play
let off = [] // undo functions

const tracksHeard = () => state.phase === 'ready' && !state.mixAtRate

// ---- clocks --------------------------------------------------------------------------------

/** When context time `c` is heard (performance.now() ms), as far as the browser says. */
const heardAt = (c) => {
  const ts = ctx.getOutputTimestamp?.()
  if (ts?.performanceTime > 0 && ts.contextTime > 0) return ts.performanceTime + (c - ts.contextTime) * 1000
  return performance.now() + (c - ctx.currentTime + (ctx.outputLatency || ctx.baseLatency || 0)) * 1000
}
const videoAt = (ms) => {
  const f = frame && Math.abs(performance.now() - frame.at) < 500 ? frame : { at: performance.now(), t: video.currentTime }
  return f.t + ((ms - f.at) / 1000) * video.playbackRate
}
const soundAt = (ms) => anchor.offset + ((ms - heardAt(anchor.when)) / 1000) * anchor.rate

const running = () => video && !video.paused && !video.ended && !video.seeking && video.readyState >= 3

// ---- playing -------------------------------------------------------------------------------

function stop() {
  const now = ctx?.currentTime ?? 0
  for (const { node, fade } of sources) {
    fade.gain.setTargetAtTime(0, now, 0.004)
    node.stop(now + 0.03)
  }
  sources = []
  anchor = null
}

function start() {
  const when = ctx.currentTime + 0.03
  const rate = video.playbackRate
  const offset = videoAt(heardAt(when)) - (knobs().nudge / 1000) * rate
  for (const key of Object.keys(nodes)) {
    const { buffer, gain } = nodes[key]
    if (offset >= buffer.duration) continue
    const node = new AudioBufferSourceNode(ctx, { buffer, playbackRate: rate })
    const fade = new GainNode(ctx, { gain: 0 })
    fade.gain.setTargetAtTime(1, when, 0.004)
    node.connect(fade).connect(gain)
    node.start(when + Math.max(0, -offset) / rate, Math.max(0, offset))
    sources.push({ node, fade })
  }
  anchor = { when, offset: offset + (knobs().nudge / 1000) * rate, rate }
  offs = []
  settledAt = performance.now() + 400
}

function applyVolumes() {
  if (!ctx) return
  const now = ctx.currentTime
  for (const { key } of TRACKS) nodes[key]?.gain.gain.setTargetAtTime(trackGain(state.volumes[key]), now, 0.015)
  if (virtual) master.gain.setTargetAtTime(virtual.muted ? 0 : virtual.volume, now, 0.015)
}

/** Whatever happened to the video: the sound does the same. */
function follow() {
  if (!video) return
  set({ rate: video.playbackRate, mixAtRate: knobs().speed === 'mix' && video.playbackRate !== 1 })
  if (state.phase !== 'ready') return
  const heard = tracksHeard()
  real('muted').set.call(video, heard || virtual.muted)
  if (!heard) real('volume').set.call(video, virtual.volume)
  if (heard && ctx.state !== 'running') ctx.resume()
  if (!heard || !running()) return stop()
  if (anchor && anchor.rate === video.playbackRate) return
  stop()
  start()
}

/** The volume slider and the mute button keep talking to the video element, but move the master gain. */
function takeVolume() {
  virtual = { muted: real('muted').get.call(video), volume: real('volume').get.call(video) }
  const changed = () => {
    applyVolumes()
    if (!tracksHeard()) follow()
    video.dispatchEvent(new Event('volumechange'))
  }
  Object.defineProperty(video, 'muted', {
    configurable: true,
    get: () => virtual.muted,
    set: (v) => ((virtual.muted = Boolean(v)), changed()),
  })
  Object.defineProperty(video, 'volume', {
    configurable: true,
    get: () => virtual.volume,
    set: (v) => ((virtual.volume = v), changed()),
  })
  // iOS's own fullscreen player has its own mute button: it means the Tracks, not the Mix on top of them.
  const onNative = () => {
    if (!tracksHeard() || real('muted').get.call(video)) return
    real('muted').set.call(video, true)
    video.muted = false
    set({ stats: { ...state.stats, nativeUnmutes: (state.stats.nativeUnmutes || 0) + 1 } })
  }
  video.addEventListener('volumechange', onNative)
  off.push(() => {
    video.removeEventListener('volumechange', onNative)
    const v = virtual
    virtual = null
    delete video.muted
    delete video.volume
    video.volume = v.volume
    video.muted = v.muted
  })
}

const median = (a) => [...a].sort((x, y) => x - y)[Math.floor(a.length / 2)]

function watchDrift() {
  let on = true
  const check = (now, meta) => {
    if (!on) return
    video.requestVideoFrameCallback?.(check)
    frame = { at: meta.expectedDisplayTime, t: meta.mediaTime }
    if (!anchor || !running() || performance.now() < settledAt) return
    offs.push((soundAt(meta.expectedDisplayTime) - meta.mediaTime) / anchor.rate)
    if (offs.length < 30) return
    const d = median(offs)
    offs = []
    set({ stats: { ...state.stats, offMs: Math.round(d * 1000), latencyMs: Math.round((ctx.outputLatency || 0) * 1000), fixes } })
    if (Math.abs(d) > LATE_S) {
      fixes += 1
      stop()
      start()
    }
  }
  if (video.requestVideoFrameCallback) video.requestVideoFrameCallback(check)
  else set({ stats: { ...state.stats, offMs: 'no frame callback' } })
  off.push(() => (on = false))
}

// ---- loading -------------------------------------------------------------------------------

async function load() {
  const { id } = state
  const t0 = performance.now()
  set({ phase: 'loading', progress: 0 })
  try {
    // In the handler of the first touch: a later one isn't allowed to make a sound on iOS.
    if (navigator.audioSession) navigator.audioSession.type = 'playback'
    ctx = new AudioContext({ latencyHint: 'interactive' })
    ctx.resume()
    master = new GainNode(ctx)
    master.connect(ctx.destination)
    const wanted = state.tracks.filter((t) => !t.silent).map((t) => t.name)
    const done = Object.fromEntries(wanted.map((k) => [k, 0]))
    const files = await Promise.all(
      wanted.map(async (key) => {
        const res = await fetch(`/api/video/${id}/tracks/${key}?wait=${knobs().wait}`)
        if (!res.ok) throw new Error(`Track ${key}: ${res.status}`)
        const size = Number(res.headers.get('Content-Length')) || 1
        const reader = res.body.getReader()
        const parts = []
        let got = 0
        for (;;) {
          const { done: end, value } = await reader.read()
          if (end) break
          parts.push(value)
          got += value.length
          done[key] = got / size
          set({ progress: Object.values(done).reduce((a, b) => a + b, 0) / wanted.length })
        }
        return new Blob(parts).arrayBuffer()
      }),
    )
    const t1 = performance.now()
    const bytes = files.reduce((s, f) => s + f.byteLength, 0)
    const buffers = await Promise.all(files.map((f) => ctx.decodeAudioData(f)))
    if (state.id !== id) return
    nodes = {}
    wanted.forEach((key, i) => {
      const gain = new GainNode(ctx, { gain: 0 })
      const analyser = new AnalyserNode(ctx, { fftSize: 1024 })
      gain.connect(master)
      gain.connect(analyser)
      nodes[key] = { buffer: buffers[i], gain, analyser }
    })
    takeVolume()
    watchDrift()
    const mb = buffers.reduce((s, b) => s + b.length * b.numberOfChannels * 4, 0) / 1e6
    set({
      phase: 'ready',
      stats: {
        loadMs: Math.round(t1 - t0),
        decodeMs: Math.round(performance.now() - t1),
        downloadMB: +(bytes / 1e6).toFixed(1),
        memoryMB: Math.round(mb),
      },
    })
    applyVolumes()
    follow()
  } catch (err) {
    console.error(err)
    if (state.id === id) set({ phase: 'failed', volumes: FULL, stats: { error: String(err.message || err) } })
  }
}

/** The first touch loads the Tracks; until they are there the Mix plays on. */
export function setVolumes(patch) {
  const volumes = { ...state.volumes, ...patch }
  set({ volumes })
  if (knobs().remember === 'all') localStorage.setItem(REMEMBER, JSON.stringify(volumes))
  else localStorage.removeItem(REMEMBER)
  if (state.phase === 'idle') load()
  applyVolumes()
}

/** How loud a Track is right now, 0 to 1, after its volume. */
export function level(key) {
  const a = nodes[key]?.analyser
  if (!a || !anchor) return 0
  const data = new Float32Array(a.fftSize)
  a.getFloatTimeDomainData(data)
  const rms = Math.sqrt(data.reduce((s, x) => s + x * x, 0) / data.length)
  return Math.max(0, Math.min(1, 1 + (20 * Math.log10(rms || 1e-9)) / 50))
}

// 'emptied' is a quality switch: the video starts again from another file and seeks back.
const FOLLOWED = ['play', 'playing', 'pause', 'waiting', 'seeking', 'seeked', 'ratechange', 'ended', 'emptied', 'canplay', 'stalled']

export async function attach(el, id) {
  detach()
  video = el
  set({ id, tracks: [], phase: 'idle', progress: 0, volumes: FULL, stats: {} })
  const jumped = () => ((frame = null), stop(), follow())
  for (const e of FOLLOWED) el.addEventListener(e, follow)
  el.addEventListener('seeking', jumped)
  el.addEventListener('emptied', jumped)
  el.addEventListener('ratechange', jumped)
  off.push(() => {
    for (const e of FOLLOWED) el.removeEventListener(e, follow)
    el.removeEventListener('seeking', jumped)
    el.removeEventListener('emptied', jumped)
    el.removeEventListener('ratechange', jumped)
  })
  const { tracks } = await (await fetch(`/api/video/${id}/tracks`)).json()
  if (state.id !== id || video !== el) return
  set({ tracks })
  const kept = knobs().remember === 'all' && localStorage.getItem(REMEMBER)
  if (tracks.length && kept && !isMix(JSON.parse(kept))) setVolumes(JSON.parse(kept))
}

export function detach() {
  stop()
  off.reverse().forEach((f) => f())
  off = []
  nodes = {}
  frame = null
  fixes = 0
  ctx?.close()
  ctx = null
  video = null
}

if (import.meta.env.DEV) window.__tracks = { getState, setVolumes, level, video: () => video, ctx: () => ctx }
/** After one of the bar's switches changed. */
export function refresh() {
  if (!video) return
  stop()
  follow()
  set({})
}
