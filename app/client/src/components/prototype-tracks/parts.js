// PROTOTYPE, throwaway (#98). Never merge. Pieces the three variants share.
import React from 'react'
import SportsEsportsIcon from '@mui/icons-material/SportsEsports'
import MicIcon from '@mui/icons-material/Mic'
import GroupsIcon from '@mui/icons-material/Groups'
import MusicNoteIcon from '@mui/icons-material/MusicNote'
import { TRACKS, knobs, level, setVolumes, useTracks } from './trackEngine'

export const ICONS = { game: SportsEsportsIcon, mic: MicIcon, voice: GroupsIcon, other: MusicNoteIcon }
export const COLORS = { game: '#64B5F6', mic: '#AED581', voice: '#FFD54F', other: '#F06292' }
const PEOPLE = { game: 'Game', mic: 'Nico', voice: 'Friends', other: 'Music & PC' }

/** The Tracks to show, with their names, and whether each can be moved. */
export function useShown() {
  const s = useTracks()
  const { silent, names } = knobs()
  const shown = TRACKS.map((t) => ({
    ...t,
    name: names === 'people' ? PEOPLE[t.key] : t.name,
    silent: Boolean(s.tracks.find((x) => x.name === t.key)?.silent),
  })).filter((t) => !(t.silent && silent === 'hide'))
  const off = s.phase === 'failed' || s.mixAtRate
  const note =
    s.phase === 'failed'
      ? "The Tracks can't be played here."
      : s.mixAtRate
        ? 'Track volumes work at normal speed only.'
        : s.phase === 'loading'
          ? `Loading Tracks… ${Math.round(s.progress * 100)} %`
          : null
  return { ...s, shown, off, note }
}

/** 0 before a mute, so that the same button brings the volume back. */
const before = {}
export const toggle = (key, volumes) => {
  if (volumes[key] > 0) {
    before[key] = volumes[key]
    setVolumes({ [key]: 0 })
  } else setVolumes({ [key]: before[key] || 100 })
}

/** A fader for mouse, finger and keys. `vertical` ones fill their parent's height. */
export function Fader({ label, value, onChange, vertical, color = '#fff', disabled, meter }) {
  const ref = React.useRef(null)
  const bar = React.useRef(null)
  React.useEffect(() => {
    if (!meter) return undefined
    let id
    let shown = 0
    const draw = () => {
      shown = Math.max(level(meter), shown - 0.03)
      if (bar.current) bar.current.style.transform = vertical ? `scaleY(${shown})` : `scaleX(${shown})`
      id = requestAnimationFrame(draw)
    }
    draw()
    return () => cancelAnimationFrame(id)
  }, [meter, vertical])
  const move = (e) => {
    const r = ref.current.getBoundingClientRect()
    const f = vertical ? (r.bottom - e.clientY) / r.height : (e.clientX - r.left) / r.width
    onChange(Math.round(Math.max(0, Math.min(1, f)) * 100))
  }
  const keys = { ArrowUp: 5, ArrowRight: 5, ArrowDown: -5, ArrowLeft: -5 }
  const thick = 6
  return (
    <div
      ref={ref}
      role="slider"
      tabIndex={disabled ? -1 : 0}
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={value}
      aria-disabled={disabled}
      aria-orientation={vertical ? 'vertical' : 'horizontal'}
      onPointerDown={(e) => {
        if (disabled) return
        e.preventDefault()
        ref.current.setPointerCapture(e.pointerId)
        move(e)
      }}
      onPointerMove={(e) => !disabled && ref.current.hasPointerCapture(e.pointerId) && move(e)}
      onKeyDown={(e) => {
        if (disabled || !keys[e.key]) return
        e.preventDefault()
        e.stopPropagation()
        onChange(Math.max(0, Math.min(100, value + keys[e.key])))
      }}
      style={{
        position: 'relative',
        touchAction: 'none',
        cursor: disabled ? 'default' : 'pointer',
        opacity: disabled ? 0.35 : 1,
        flex: 1,
        alignSelf: vertical ? 'center' : 'stretch',
        ...(vertical ? { width: 36, minHeight: 0 } : { height: 32, minWidth: 0 }),
      }}
    >
      <div
        style={{
          position: 'absolute',
          borderRadius: 9,
          overflow: 'hidden',
          background: '#FFFFFF2E',
          ...(vertical
            ? { left: '50%', marginLeft: -thick / 2, width: thick, top: 0, bottom: 0 }
            : { top: '50%', marginTop: -thick / 2, height: thick, left: 0, right: 0 }),
        }}
      >
        <div
          style={{
            position: 'absolute',
            background: color,
            opacity: meter ? 0.45 : 1,
            ...(vertical ? { bottom: 0, left: 0, right: 0, height: `${value}%` } : { left: 0, top: 0, bottom: 0, width: `${value}%` }),
          }}
        />
        {meter && (
          <div
            ref={bar}
            style={{
              position: 'absolute',
              inset: 0,
              background: color,
              transformOrigin: vertical ? 'bottom' : 'left',
              transform: 'scale(0)',
            }}
          />
        )}
      </div>
      <div
        style={{
          position: 'absolute',
          width: 14,
          height: 14,
          borderRadius: 14,
          background: '#fff',
          boxShadow: '0 1px 3px #0008',
          ...(vertical
            ? { left: '50%', marginLeft: -7, bottom: `calc(${value}% - ${(value / 100) * 14}px)` }
            : { top: '50%', marginTop: -7, left: `calc(${value}% - ${(value / 100) * 14}px)` }),
        }}
      />
    </div>
  )
}

/** A panel above a control bar button. Opens on hover or click with a mouse, on a tap with a finger, stays while used. */
export function Above({ button, children, style }) {
  const [open, setOpen] = React.useState(false)
  const root = React.useRef(null)
  const timer = React.useRef()
  const byTouch = React.useRef(false)
  // The player cuts off what sticks out of it, and on a phone held sideways it is low.
  const [room, setRoom] = React.useState(400)
  React.useLayoutEffect(() => {
    if (!open) return
    const player = root.current.closest('.media-default-skin').getBoundingClientRect()
    setRoom(root.current.getBoundingClientRect().top - player.top - 18)
  }, [open])
  React.useEffect(() => {
    if (!open) return undefined
    const outside = (e) => !root.current.contains(e.target) && setOpen(false)
    document.addEventListener('pointerdown', outside, true)
    return () => document.removeEventListener('pointerdown', outside, true)
  }, [open])
  const later = (v, ms) => {
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setOpen(v), ms)
  }
  return (
    <div
      ref={root}
      style={{ position: 'relative', display: 'flex' }}
      onPointerDown={(e) => (byTouch.current = e.pointerType !== 'mouse')}
      onPointerEnter={(e) => e.pointerType === 'mouse' && later(true, 150)}
      onPointerLeave={(e) => e.pointerType === 'mouse' && !e.buttons && later(false, 350)}
    >
      {button({ open, setOpen, byTouch })}
      {open && (
        <div
          className="media-surface"
          onClick={(e) => e.stopPropagation()}
          style={{ position: 'absolute', bottom: 'calc(100% + 10px)', borderRadius: 16, zIndex: 20, color: '#fff', '--room': `${room}px`, ...style }}
        >
          {/* A bridge, so the way from the button to the panel doesn't close it. */}
          <div style={{ position: 'absolute', top: '100%', left: 0, right: 0, height: 12 }} />
          {children}
        </div>
      )}
    </div>
  )
}

export const Spinner = () => (
  <span
    style={{
      width: 12,
      height: 12,
      borderRadius: 12,
      border: '2px solid #FFFFFF44',
      borderTopColor: '#fff',
      animation: 'proto-spin 0.8s linear infinite',
      display: 'inline-block',
    }}
  >
    <style>{'@keyframes proto-spin{to{transform:rotate(360deg)}}'}</style>
  </span>
)
