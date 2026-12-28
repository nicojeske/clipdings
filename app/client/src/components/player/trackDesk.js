// What the volume desk of a Clip with Tracks shows and loads, in every situation. Pure functions
// of one state; trackSound.js keeps that state and makes the sound, VolumeDesk.js draws it.

export const TRACK_NAMES = { game: 'Game', mic: 'Mic', voice: 'Voice', other: 'Other' }
const FULL = 100
// The Tracks are held decoded in memory: 460 MB for 5 minutes, the longest that was tried.
// Up to 5:00 as the player shows it, since a file cut to 5 minutes is rarely exactly that long.
const TOO_LONG_S = 5 * 60 + 1

/** `tracks` and `files` are `tracks` and `track_files` of the Clip's details. */
export const newDesk = ({ tracks, files }) => ({
  tracks,
  files,
  seconds: null, // the length of what plays, null until it is known
  rate: 1,
  touched: false,
  volumes: fullVolumes(tracks),
  loading: 'none', // none | running | done | failed
  progress: 0, // 0 to 1
})

const fullVolumes = (tracks) => Object.fromEntries(tracks.map(({ name }) => [name, { percent: FULL, muted: false }]))
const touch = (desk, track, volume) => ({ ...desk, touched: true, volumes: { ...desk.volumes, [track]: volume } })
const percentOf = ({ percent, muted }) => (muted ? 0 : percent)

export const moveFader = (desk, track, percent) => touch(desk, track, { percent, muted: false })

/** Like the main mute button: the same press brings the volume back. */
export const toggleMute = (desk, track) => {
  const volume = desk.volumes[track]
  if (percentOf(volume) > 0) return touch(desk, track, { ...volume, muted: true })
  return touch(desk, track, { percent: volume.percent || FULL, muted: false })
}

/** The Mix is what plays from here on, so the volumes are those of the Mix. */
export const loadingFailed = (desk) => ({ ...desk, loading: 'failed', volumes: fullVolumes(desk.tracks) })

/** Squared, as in SteamReplay: 50 % sounds alike in both. */
export const trackGain = (desk, track) => (percentOf(desk.volumes[track]) / 100) ** 2

// Why the Tracks can't play and the faders do nothing, the reason that lasts longest first.
const obstacle = ({ files, loading, seconds, rate }) => {
  if (!files || loading === 'failed') return "The Tracks can't be played here."
  if (seconds >= TOO_LONG_S) return 'This clip is too long for Track volumes'
  if (rate !== 1) return 'Track volumes work at normal speed only.'
  return null
}

/** The Tracks whose files the player needs now: none before the first touch, and never a silent one. */
export const tracksToLoad = (desk) => {
  const { files, loading, seconds, touched, tracks } = desk
  if (!touched || !files || loading === 'failed' || seconds === null || seconds >= TOO_LONG_S) return []
  return tracks.filter((t) => !t.silent).map((t) => t.name)
}

/** Whether the Tracks are what is heard, instead of the Mix. */
export const tracksPlay = (desk) => desk.loading === 'done' && !obstacle(desk)

export const deskView = (desk) => {
  const reason = obstacle(desk)
  const busy = !reason && desk.touched && desk.loading !== 'done'
  const faders = desk.tracks.map(({ name: track, silent }) => {
    const percent = percentOf(desk.volumes[track])
    const muted = percent === 0
    return { track, name: TRACK_NAMES[track], percent, muted, silent: Boolean(silent), usable: !reason && !silent }
  })
  return {
    faders,
    text: reason || (busy ? `Loading Tracks… ${Math.round(desk.progress * 100)} %` : null),
    busy,
    dot: faders.some((f) => f.percent !== FULL),
  }
}
