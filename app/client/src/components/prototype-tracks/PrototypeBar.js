// PROTOTYPE, throwaway (#98). Never merge. The bar that is no part of the design: variant, clip, switches, state.
import React from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import { refresh, useTracks, knobs } from './trackEngine'

export const VARIANTS = { A: 'Mixing desk in the volume', B: 'Presets button', C: 'Strip below the video' }
const CLIPS = {
  erleuchtung: 'Big Walk clip',
  bodycam: 'Bodycam clip',
  silent: 'Mic and Other silent',
  notracks: 'No Tracks',
  broken: "Tracks don't load",
  sync: 'Sync test (flash + click)',
  long: '5 minutes (memory)',
}
const KNOBS = {
  speed: { label: 'Other speeds', values: { pitch: 'Tracks, pitch changes', mix: 'play the Mix' } },
  silent: { label: 'Silent Track', values: { dim: 'dimmed', hide: 'hidden' } },
  names: { label: 'Names', values: { tracks: 'Game, Mic, Voice, Other', people: 'Game, Nico, Friends, …' } },
  remember: { label: 'Volumes', values: { no: 'forgotten', all: 'kept for all clips' } },
  wait: { label: 'Server needs', values: { 0: 'no time', 3000: '3 s per Track' } },
}

export const useVariant = () => {
  const [q] = useSearchParams()
  return VARIANTS[q.get('variant')] ? q.get('variant') : 'A'
}

export function PrototypeBar() {
  const s = useTracks()
  const variant = useVariant()
  const [q, setQ] = useSearchParams()
  const { pathname } = useLocation()
  const [open, setOpen] = React.useState(window.innerWidth > 900)
  const put = (k, v) => {
    const next = new URLSearchParams(q)
    next.set(k, v)
    setQ(next, { replace: true })
    setTimeout(refresh)
  }
  const go = React.useCallback(
    (d) => {
      const keys = Object.keys(VARIANTS)
      put('variant', keys[(keys.indexOf(variant) + d + keys.length) % keys.length])
    },
    // eslint-disable-next-line
    [variant, q],
  )
  React.useEffect(() => {
    const onKey = (e) => {
      if (document.activeElement && document.activeElement !== document.body) return
      if (e.key === 'ArrowRight') go(1)
      if (e.key === 'ArrowLeft') go(-1)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go])
  if (!import.meta.env.DEV) return null
  const button = { background: '#0002', border: '1px solid #0004', borderRadius: 8, color: '#000', padding: '4px 10px', cursor: 'pointer', font: 'inherit' }
  const select = { ...button, padding: '4px 4px' }
  const { nudge } = knobs()
  return (
    <div
      style={{ position: 'fixed', top: 8, left: '50%', transform: 'translateX(-50%)', zIndex: 9999, background: '#FFEB3B', color: '#000', borderRadius: 12, padding: 8, font: '12px/1.4 monospace', boxShadow: '0 4px 20px #000A', width: 'max-content', maxWidth: 'calc(100vw - 16px)', boxSizing: 'border-box' }}
    >
      <div style={{ display: 'flex', gap: 6, alignItems: 'center', justifyContent: 'center' }}>
        <button type="button" style={button} onClick={() => go(-1)}>←</button>
        <b style={{ minWidth: 200, textAlign: 'center' }}>{variant} ({VARIANTS[variant]})</b>
        <button type="button" style={button} onClick={() => go(1)}>→</button>
        <button type="button" style={button} onClick={() => setOpen(!open)}>{open ? '▴' : '▾'}</button>
      </div>
      {open && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 8, justifyContent: 'center', maxWidth: 900 }}>
          <label>Clip{' '}
            <select style={select} value={pathname.split('/').pop()} onChange={(e) => window.location.assign(`/watch/${e.target.value}?${q}`)}>
              {Object.entries(CLIPS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          {Object.entries(KNOBS).map(([k, { label, values }]) => (
            <label key={k}>{label}{' '}
              <select style={select} value={String(knobs()[k])} onChange={(e) => put(k, e.target.value)}>
                {Object.entries(values).map(([v, n]) => <option key={v} value={v}>{n}</option>)}
              </select>
            </label>
          ))}
          <span>Sound later by{' '}
            <button type="button" style={button} onClick={() => put('nudge', nudge - 10)}>−</button> {nudge} ms{' '}
            <button type="button" style={button} onClick={() => put('nudge', nudge + 10)}>+</button>
          </span>
          <div style={{ flexBasis: '100%', textAlign: 'center' }}>
            {s.tracks.length ? s.phase : 'no Tracks'} · {Object.entries(s.volumes).map(([k, v]) => `${k} ${v}`).join(' · ')} · speed {s.rate}
            {s.mixAtRate && ' (Mix)'}
            <br />
            {Object.entries(s.stats).map(([k, v]) => `${k} ${v}`).join(' · ') || 'touch a Track to load them'}
          </div>
        </div>
      )}
    </div>
  )
}
