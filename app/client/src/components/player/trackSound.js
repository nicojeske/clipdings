// Plays the Tracks of a Clip in place of its video's own sound, the Mix. No React in here.
//
// The Track files are decoded into Web Audio and played beside the muted video, which is the clock:
// whatever happens to the video, the sound follows. Until the Tracks are there, and wherever they
// can't be, the video keeps its own sound. trackDesk.js decides which of the two it is.
//
// The player library talks to the video element about volume and mute. Once the Tracks are there,
// `volume` and `muted` of that one element are overridden to move the gain of all Tracks instead,
// so the main volume and mute act on whatever is heard and the library needs no change.
import { loadingFailed, moveFader, newDesk, toggleMute, trackGain, tracksPlay, tracksToLoad } from './trackDesk'

const TOLERANCE_S = 0.03 // the sound is started again when it is further than this from the picture
const FRAMES = 30 // the distance is the median over this many video frames
const SETTLE_MS = 400 // both clocks need a moment after a start before their word counts
const LEAD_S = 0.03 // how far ahead a start is scheduled, so that all Tracks start together
const NO_FRAME_MS = 250 // a start waits this long for the picture to move, which it doesn't in a hidden tab
const FADE_S = 0.004 // time constant, against clicks when a sound starts or stops
const EMPTY_BYTES = 2000 // a Track file below this holds no more than a few packets
const MAX_RATE = 48000 // Hz; a sound card at 192 kHz would quadruple the memory for nothing

const real = (prop) => Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, prop)
const realMuted = real('muted')
const realVolume = real('volume')

const median = (numbers) => [...numbers].sort((a, b) => a - b)[Math.floor(numbers.length / 2)]
const mean = (numbers) => numbers.reduce((sum, n) => sum + n, 0) / numbers.length

/** `urlOf(track)` is where a Track file is; `tracks` and `files` as in trackDesk's newDesk. */
export function createTrackSound(video, { urlOf, tracks, files }) {
  let desk = newDesk({ tracks, files })
  const listeners = new Set()
  const ending = new AbortController()
  const { signal } = ending

  let ctx = null // created in the handler of the first touch: later, iOS wouldn't let it make a sound
  let running = null // settles once the browser lets the context run
  let mixer = null // {out: {gain, analyser}, channels: {track: {buffer, gain, analyser}}} once the Tracks are there
  let slider = null // {volume, muted} as the player sees them, while they are overridden
  let silenced = false // whether the video is muted because the Tracks play
  let sound = null // what plays: {when, offset, nodes}; context time `when` is second `offset` of the Clip
  let frame = null // the last video frame: {at: performance time in ms, second: of the Clip}
  let starting = null // the timer of a start that waits for the picture
  let distances = [] // of the sound from the picture in seconds, one per frame
  let settledAt = 0

  // ---- the two clocks ----------------------------------------------------------------------

  /** The performance time (ms) at which context time `t` is heard, as far as the browser knows. */
  const heardAt = (t) => {
    const stamp = ctx.getOutputTimestamp?.()
    if (stamp?.performanceTime > 0 && stamp.contextTime > 0) {
      return stamp.performanceTime + (t - stamp.contextTime) * 1000
    }
    return performance.now() + (t - ctx.currentTime + (ctx.outputLatency || ctx.baseLatency || 0)) * 1000
  }
  /** The second of the Clip that is on screen at a performance time. Only at 1x, like all sound here. */
  const pictureAt = (ms) => {
    const now = performance.now()
    const from = frame && now - frame.at < NO_FRAME_MS ? frame : { at: now, second: video.currentTime }
    return from.second + (ms - from.at) / 1000
  }
  const videoRuns = () => !video.paused && !video.ended && !video.seeking && video.readyState >= 3

  // ---- playing -----------------------------------------------------------------------------

  /** The video's own sound off, because the Tracks are heard instead. */
  function silenceVideo() {
    silenced = true
    realMuted.set.call(video, true)
  }

  function start() {
    clearTimeout(starting)
    starting = null
    const when = ctx.currentTime + LEAD_S
    const offset = pictureAt(heardAt(when))
    const nodes = []
    for (const { buffer, gain } of Object.values(mixer.channels)) {
      if (!buffer || offset >= buffer.duration) continue // a Track may end before the Clip does
      const source = new AudioBufferSourceNode(ctx, { buffer })
      const fade = new GainNode(ctx, { gain: 0 })
      fade.gain.setTargetAtTime(1, when, FADE_S)
      source.connect(fade).connect(gain)
      source.onended = () => fade.disconnect()
      source.start(when + Math.max(0, -offset), Math.max(0, offset))
      nodes.push({ source, fade })
    }
    const started = { when, offset, nodes }
    sound = started
    distances = []
    settledAt = performance.now() + SETTLE_MS
    // The first time it is the Mix that plays until then.
    if (!silenced) setTimeout(() => sound === started && silenceVideo(), LEAD_S * 1000)
  }

  function stop() {
    clearTimeout(starting)
    starting = null
    if (!sound) return
    const now = ctx.currentTime
    for (const { source, fade } of sound.nodes) {
      fade.gain.cancelScheduledValues(now)
      fade.gain.setTargetAtTime(0, now, FADE_S)
      source.stop(now + 8 * FADE_S)
    }
    sound = null
  }

  /** Whatever happened to the video or the desk: the right sound plays, or none. */
  function follow() {
    if (!mixer) return
    if (!tracksPlay(desk)) {
      silenced = false
      realMuted.set.call(video, slider.muted)
      realVolume.set.call(video, slider.volume)
      return stop()
    }
    if (ctx.state !== 'running') ctx.resume().catch(() => {}) // a phone call interrupts it
    if (!videoRuns()) {
      silenceVideo()
      return stop()
    }
    // After a play or a seek the picture stands still for some 50 ms, and nothing says for how
    // long. A sound started now would be that much early, so onFrame starts it.
    if (!sound) starting ??= setTimeout(start, NO_FRAME_MS)
  }

  /** The video starts, stops or jumps, so what was known about its clock is worthless. */
  function interrupted() {
    frame = null
    stop()
    follow()
  }

  function onFrame(at, second) {
    if (!videoRuns()) return // the frame of a paused video says nothing about its clock
    const moves = frame !== null && second > frame.second
    frame = { at, second }
    if (starting && moves) start()
    if (!sound || performance.now() < settledAt) return
    distances.push(sound.offset + (at - heardAt(sound.when)) / 1000 - second)
    if (distances.length < FRAMES) return
    const distance = median(distances)
    distances = []
    if (Math.abs(distance) <= TOLERANCE_S) return
    stop()
    start()
  }

  function watchFrames() {
    if (!video.requestVideoFrameCallback) {
      // An older Firefox: its currentTime is less exact, but keeps the sound from running away.
      const timer = setInterval(() => onFrame(performance.now(), video.currentTime), 40)
      signal.addEventListener('abort', () => clearInterval(timer))
      return
    }
    let id
    const next = () => {
      id = video.requestVideoFrameCallback((_, meta) => {
        onFrame(meta.expectedDisplayTime, meta.mediaTime)
        next()
      })
    }
    next()
    signal.addEventListener('abort', () => video.cancelVideoFrameCallback(id))
  }

  // ---- volume ------------------------------------------------------------------------------

  function applyGains() {
    if (!mixer) return
    const glide = (node, value) => node.gain.setTargetAtTime(value, ctx.currentTime, 0.015)
    for (const [track, { gain }] of Object.entries(mixer.channels)) glide(gain, trackGain(desk, track))
    glide(mixer.out.gain, slider.muted ? 0 : slider.volume)
  }

  function takeVolume() {
    slider = { volume: realVolume.get.call(video), muted: realMuted.get.call(video) }
    const override = (prop, clean) =>
      Object.defineProperty(video, prop, {
        configurable: true,
        get: () => slider[prop],
        set: (value) => {
          slider[prop] = clean(value)
          applyGains()
          follow()
          video.dispatchEvent(new Event('volumechange'))
        },
      })
    override('volume', Number)
    override('muted', Boolean)
    // Apple's own fullscreen player has a mute button that goes past the override. Turning the
    // sound on there means the Tracks, not the Mix on top of them.
    const onNative = () => {
      if (!silenced || realMuted.get.call(video)) return
      silenceVideo()
      video.muted = false
    }
    video.addEventListener('volumechange', onNative, { signal })
  }

  function giveVolumeBack() {
    if (!slider) return
    delete video.volume
    delete video.muted
    if (!video.isConnected) return // the player is closing, and must not make a last sound
    video.volume = slider.volume
    video.muted = slider.muted
  }

  // ---- loading -----------------------------------------------------------------------------

  function openContext() {
    if (navigator.audioSession) navigator.audioSession.type = 'playback' // else an iPhone's silent switch mutes it
    ctx = new AudioContext({ latencyHint: 'interactive' })
    ctx.addEventListener('statechange', () => signal.aborted || follow())
    running = ctx.resume()
    running.catch(() => {}) // looked at once the files are there
  }

  function closeContext() {
    if (!ctx) return
    if (navigator.audioSession) navigator.audioSession.type = 'auto'
    ctx.close().catch(() => {})
    ctx = null
  }

  async function download(url, signal, onShare) {
    const response = await fetch(url, { signal })
    if (!response.ok) throw new Error(`${url}: ${response.status}`)
    const size = Number(response.headers.get('Content-Length'))
    const reader = response.body.getReader()
    const parts = []
    let got = 0
    for (;;) {
      const { done, value } = await reader.read()
      if (done) return new Blob(parts).arrayBuffer()
      parts.push(value)
      got += value.length
      if (size) onShare(Math.min(1, got / size))
    }
  }

  /**
   * The sound of a Track file, or null for one with next to nothing in it, which browsers refuse to
   * decode: that of a Track that ended before the trimmed Clip starts. The others play all the same.
   */
  async function decode(decoder, file) {
    const size = file.byteLength // decoding takes the bytes away
    try {
      return await decoder.decodeAudioData(file)
    } catch (error) {
      if (size < EMPTY_BYTES) return null
      throw error
    }
  }

  const newMeteredGain = (gain, to) => {
    const node = new GainNode(ctx, { gain })
    const analyser = new AnalyserNode(ctx, { fftSize: 1024 })
    node.connect(to)
    node.connect(analyser)
    return { gain: node, analyser }
  }

  async function load(names) {
    change({ ...desk, loading: 'running' })
    const downloads = new AbortController()
    signal.addEventListener('abort', () => downloads.abort())
    try {
      const shares = names.map(() => 0)
      const decoder = ctx.sampleRate > MAX_RATE ? new OfflineAudioContext(2, 1, MAX_RATE) : ctx
      const buffers = await Promise.all(
        names.map(async (track, i) => {
          const file = await download(urlOf(track), downloads.signal, (share) => {
            shares[i] = share
            change({ ...desk, progress: mean(shares) })
          })
          return decode(decoder, file)
        }),
      )
      await running
      if (signal.aborted) return
      const out = newMeteredGain(0, ctx.destination)
      const channels = names.map((track, i) => [track, { buffer: buffers[i], ...newMeteredGain(0, out.gain) }])
      takeVolume()
      mixer = { out, channels: Object.fromEntries(channels) }
      watchFrames()
      change({ ...desk, loading: 'done' })
    } catch (error) {
      if (signal.aborted) return
      console.error('The Tracks could not be loaded:', error)
      downloads.abort()
      closeContext()
      change(loadingFailed(desk))
    }
  }

  // ---- the desk ----------------------------------------------------------------------------

  function change(next) {
    desk = next
    listeners.forEach((listener) => listener())
    const names = desk.loading === 'none' ? tracksToLoad(desk) : []
    if (names.length) load(names)
    applyGains()
    follow()
  }

  function touch(next) {
    try {
      if (!ctx) openContext()
      change(next)
    } catch (error) {
      console.error('No Web Audio here:', error)
      change(loadingFailed(next))
    }
  }

  const learnLength = () => video.duration > 0 && change({ ...desk, seconds: video.duration })
  const on = (names, handler) => names.forEach((name) => video.addEventListener(name, handler, { signal }))
  on(['playing', 'canplay', 'seeked'], follow)
  // 'emptied' is a quality switch: the video starts again from another file and seeks back.
  on(['play', 'pause', 'waiting', 'seeking', 'ended', 'emptied'], interrupted)
  on(['ratechange'], () => change({ ...desk, rate: video.playbackRate }))
  on(['loadedmetadata', 'durationchange'], learnLength)
  document.addEventListener('visibilitychange', follow, { signal })
  desk.rate = video.playbackRate
  learnLength()

  return {
    subscribe: (listener) => {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    desk: () => desk,
    moveFader: (track, percent) => touch(moveFader(desk, track, percent)),
    toggleMute: (track) => touch(toggleMute(desk, track)),
    /** Whether Track files can be had for what plays now, which an edit of the Clip changes. */
    setFiles: (possible) => possible !== desk.files && change({ ...desk, files: possible }),
    /** How loud a Track is right now after its volume, or everything together without a name: 0 to 1. */
    level: (track) => {
      const { analyser } = (track ? mixer?.channels[track] : mixer?.out) ?? {}
      if (!analyser || !sound) return 0
      const samples = new Float32Array(analyser.fftSize)
      analyser.getFloatTimeDomainData(samples)
      const rms = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length)
      return Math.max(0, Math.min(1, 1 + Math.log10(rms || 1e-9) / 2.5)) // -50 dBFS is the bottom
    },
    destroy: () => {
      ending.abort()
      stop()
      giveVolumeBack()
      mixer = null
      closeContext()
    },
  }
}
