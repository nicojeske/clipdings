/**
 * VolumeDesk: the volume button and popover of a Clip with Tracks, one fader for everything and one
 * per Track. What it shows is decided in trackDesk.js, what is heard in trackSound.js.
 */
import React from 'react'
import { MuteButton, usePlayer } from '@videojs/react'
import SportsEsportsIcon from '@mui/icons-material/SportsEsports'
import MicIcon from '@mui/icons-material/Mic'
import GroupsIcon from '@mui/icons-material/Groups'
import MusicNoteIcon from '@mui/icons-material/MusicNote'
import { deskView } from './trackDesk'
import { VolumeHighIcon, VolumeLowIcon, VolumeOffIcon } from './VideoSkinIcons'
import './volumeDesk.css'

const LOOK = {
  game: { Icon: SportsEsportsIcon, colour: '#64B5F6' },
  mic: { Icon: MicIcon, colour: '#AED581' },
  voice: { Icon: GroupsIcon, colour: '#FFD54F' },
  other: { Icon: MusicNoteIcon, colour: '#F06292' },
}
const STEPS = {
  ArrowUp: 5,
  ArrowRight: 5,
  ArrowDown: -5,
  ArrowLeft: -5,
  PageUp: 20,
  PageDown: -20,
  Home: -100,
  End: 100,
}
const OPEN_MS = 150
const CLOSE_MS = 350
const GAP = 10 // px between the button and the desk
const EDGE = 8 // px that stay free around the desk
const LOW = 150 // px; with less room the names go, so that the faders keep some length

/** A vertical fader for mouse, finger and keys. `level()` is how loud its sound is right now, 0 to 1. */
function Fader({ label, percent, usable = true, level, onMove }) {
  const root = React.useRef(null)
  const meter = React.useRef(null)

  React.useEffect(() => {
    if (!level) return undefined
    let id
    let shown = 0
    const draw = () => {
      shown = Math.max(level(), shown - 0.03)
      if (meter.current) meter.current.style.transform = `scaleY(${shown})`
      id = requestAnimationFrame(draw)
    }
    draw()
    return () => cancelAnimationFrame(id)
  }, [level])

  const clamp = (value) => Math.round(Math.max(0, Math.min(100, value)))
  const moveTo = (e) => {
    const { bottom, height } = root.current.getBoundingClientRect()
    onMove(clamp(((bottom - e.clientY) / height) * 100))
  }
  return (
    <div
      ref={root}
      className="volume-desk__fader"
      role="slider"
      tabIndex={usable ? 0 : -1}
      aria-label={label}
      aria-orientation="vertical"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
      aria-valuetext={`${percent} percent`}
      aria-disabled={!usable}
      onPointerDown={(e) => {
        if (!usable || e.button > 0) return
        root.current.setPointerCapture(e.pointerId)
        moveTo(e)
      }}
      onPointerMove={(e) => usable && root.current.hasPointerCapture(e.pointerId) && moveTo(e)}
      onKeyDown={(e) => {
        if (!usable || !STEPS[e.key]) return
        e.preventDefault()
        e.stopPropagation() // in the pop-up player the arrow keys open the next Clip
        onMove(clamp(percent + STEPS[e.key]))
      }}
      style={{ '--value': percent / 100 }}
    >
      <div className="volume-desk__track">
        <div
          className={`volume-desk__fill${level ? ' volume-desk__fill--metered' : ''}`}
          style={{ height: `${percent}%` }}
        />
        {level && <div ref={meter} className="volume-desk__meter" />}
      </div>
      <div className="volume-desk__thumb" />
    </div>
  )
}

function Column({ name, label, Icon, colour, muted, usable = true, title, className = '', onMute, ...fader }) {
  return (
    <div className={`volume-desk__column ${className}`} title={title} style={colour && { '--colour': colour }}>
      <Fader label={`${label} volume`} usable={usable} {...fader} />
      <button
        type="button"
        className="volume-desk__mute"
        aria-label={`Mute ${label}`}
        aria-pressed={muted}
        disabled={!usable}
        onClick={onMute}
      >
        <Icon className="media-icon" style={{ fontSize: 18 }} />
      </button>
      <span className="volume-desk__name">{name}</span>
    </div>
  )
}

function Desk({ sound, desk, place }) {
  const root = React.useRef(null)
  const volume = usePlayer((s) => s.volume)
  const muted = usePlayer((s) => s.muted)
  const setVolume = usePlayer((s) => s.setVolume)
  const toggleMuted = usePlayer((s) => s.toggleMuted)
  const { faders, text, busy } = deskView(desk)
  // One function per Track for as long as the desk is open, so that the meters aren't started over and over.
  const levels = React.useMemo(
    () => ({
      all: () => sound.level(),
      ...Object.fromEntries(desk.tracks.map(({ name }) => [name, () => sound.level(name)])),
    }),
    [sound, desk.tracks],
  )
  const metered = desk.loading === 'done'
  const silent = muted || volume === 0

  React.useLayoutEffect(() => {
    const el = root.current
    el.showPopover?.()
    const update = () => place(el)
    update()
    window.addEventListener('resize', update)
    window.addEventListener('scroll', update, { capture: true, passive: true })
    return () => {
      window.removeEventListener('resize', update)
      window.removeEventListener('scroll', update, { capture: true })
    }
  }, [place])

  return (
    <div
      ref={root}
      popover="manual"
      className="media-surface volume-desk"
      role="group"
      aria-label="Volumes"
      // Space presses the focused button here; elsewhere in the player it plays and pauses.
      onKeyDown={(e) => e.key === ' ' && e.target.tagName === 'BUTTON' && e.stopPropagation()}
    >
      <div className="volume-desk__columns">
        <Column
          className="volume-desk__column--main"
          name={silent ? 'Muted' : 'All'}
          label="Main"
          Icon={silent ? VolumeOffIcon : VolumeHighIcon}
          muted={silent}
          percent={silent ? 0 : Math.round(volume * 100)}
          level={metered ? levels.all : null}
          onMove={(percent) => setVolume(percent / 100)}
          onMute={toggleMuted}
        />
        {faders.map(({ track, name, percent, muted: off, silent: noSound, usable }) => (
          <Column
            key={track}
            className={noSound ? 'volume-desk__column--silent' : ''}
            name={noSound ? 'silent' : name}
            label={name}
            title={noSound ? `${name}: no sound in this clip` : undefined}
            {...LOOK[track]}
            muted={off}
            usable={usable}
            percent={percent}
            level={metered && !noSound ? levels[track] : null}
            onMove={(value) => sound.moveFader(track, value)}
            onMute={() => sound.toggleMute(track)}
          />
        ))}
      </div>
      <div className="volume-desk__text" role="status">
        {busy && <span className="volume-desk__spinner" />}
        {text}
      </div>
    </div>
  )
}

/** The button in the control bar. `sound` is a trackSound: this draws its desk and moves its faders. */
export default function VolumeDesk({ sound }) {
  const desk = React.useSyncExternalStore(sound.subscribe, sound.desk)
  const [open, setOpen] = React.useState(false)
  const root = React.useRef(null)
  const timer = React.useRef()
  const byFinger = React.useRef(false)

  const openNow = (value) => {
    clearTimeout(timer.current)
    setOpen(value)
  }
  const openSoon = (value, ms) => {
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setOpen(value), ms)
  }
  React.useEffect(() => () => clearTimeout(timer.current), [])

  React.useEffect(() => {
    if (!open) return undefined
    const close = () => setOpen(false)
    const outside = (e) => !root.current.contains(e.target) && close()
    const escape = (e) => e.key === 'Escape' && close()
    document.addEventListener('pointerdown', outside, true)
    document.addEventListener('keydown', escape)
    // Fullscreen covers what was in the top layer before it.
    document.addEventListener('fullscreenchange', close)
    return () => {
      document.removeEventListener('pointerdown', outside, true)
      document.removeEventListener('keydown', escape)
      document.removeEventListener('fullscreenchange', close)
    }
  }, [open])

  /** Above the button, inside the player's sides, no higher than the window. */
  const place = React.useCallback((el) => {
    const button = root.current.getBoundingClientRect()
    const player = root.current.closest('.media-default-skin').getBoundingClientRect()
    const left = Math.max(player.left, 0) + EDGE
    const right = Math.min(player.right, window.innerWidth) - EDGE - el.offsetWidth
    const middle = button.left + button.width / 2 - el.offsetWidth / 2
    const room = button.top - GAP - EDGE
    el.style.setProperty('--room', `${room}px`)
    el.toggleAttribute('data-low', room < LOW)
    el.style.left = `${Math.max(left, Math.min(right, middle))}px`
    el.style.bottom = `${window.innerHeight - button.top + GAP}px`
  }, [])

  return (
    <div
      ref={root}
      style={{ display: 'flex' }}
      onPointerDown={(e) => (byFinger.current = e.pointerType !== 'mouse')}
      onPointerEnter={(e) => e.pointerType === 'mouse' && openSoon(true, OPEN_MS)}
      onPointerLeave={(e) => e.pointerType === 'mouse' && !e.buttons && openSoon(false, CLOSE_MS)}
      onFocus={(e) => e.target.matches(':focus-visible') && openNow(true)}
      onBlur={(e) => e.relatedTarget && !root.current.contains(e.relatedTarget) && openNow(false)}
      onKeyDown={(e) => {
        byFinger.current = false
        if (e.key !== 'Escape' || !open) return
        e.stopPropagation() // closes the desk, not the pop-up player around it
        root.current.firstChild.focus() // else nothing has the focus, and the next Escape goes nowhere
        openNow(false)
      }}
    >
      <MuteButton
        render={(props) => (
          <button
            type="button"
            {...props}
            className="media-button media-button--icon media-button--mute volume-desk-button"
            aria-expanded={open}
            onClick={(e) => (byFinger.current ? openNow(!open) : props.onClick?.(e))}
          >
            <VolumeOffIcon className="media-icon media-icon--volume-off" />
            <VolumeLowIcon className="media-icon media-icon--volume-low" />
            <VolumeHighIcon className="media-icon media-icon--volume-high" />
            {deskView(desk).dot && <span className="volume-desk-button__dot" />}
          </button>
        )}
      />
      {open && <Desk sound={sound} desk={desk} place={place} />}
    </div>
  )
}
