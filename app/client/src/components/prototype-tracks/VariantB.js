// PROTOTYPE, throwaway (#98). Never merge.
// B, "What do you want to hear?": a button of its own with presets, like the quality menu; sliders behind "Adjust".
import React from 'react'
import { TRACKS, setVolumes } from './trackEngine'
import { Above, COLORS, Fader, Spinner, useShown } from './parts'

const PRESETS = [
  { name: 'Everything', volumes: { game: 100, mic: 100, voice: 100, other: 100 } },
  { name: 'Without music', needs: ['other'], volumes: { game: 100, mic: 100, voice: 100, other: 0 } },
  { name: 'Voices up front', needs: ['mic', 'voice'], volumes: { game: 45, mic: 100, voice: 100, other: 25 } },
  { name: 'Voices only', needs: ['mic', 'voice'], volumes: { game: 0, mic: 100, voice: 100, other: 0 } },
  { name: 'Game only', needs: ['mic', 'voice', 'other'], volumes: { game: 100, mic: 0, voice: 0, other: 0 } },
]

export function VariantB() {
  const { shown, volumes, off, note, phase, tracks } = useShown()
  const [adjust, setAdjust] = React.useState(false)
  const sounds = (key) => !tracks.find((t) => t.name === key)?.silent
  const offered = PRESETS.filter((p) => !p.needs || p.needs.some(sounds))
  // A silent Track's volume makes no difference, so it doesn't make the choice another one either.
  const current = offered.find((p) => TRACKS.every(({ key }) => !sounds(key) || p.volumes[key] === volumes[key]))
  const item = (active) => ({
    display: 'block',
    width: '100%',
    padding: '8px 16px',
    border: 0,
    background: active ? 'rgba(255,255,255,0.15)' : 'transparent',
    color: 'inherit',
    cursor: 'pointer',
    textAlign: 'left',
    fontSize: '0.8rem',
    fontWeight: active ? 700 : 400,
    whiteSpace: 'nowrap',
    opacity: off ? 0.4 : 1,
  })
  const label = current ? (current.name === 'Everything' ? 'Sound' : current.name) : 'Own mix'
  return (
    <Above
      style={{ right: -50, padding: '6px 0', maxHeight: 'var(--room)', overflowY: 'auto', boxSizing: 'border-box', width: adjust ? 260 : undefined }}
      button={({ open, setOpen, byTouch }) => (
        <button
          type="button"
          className="media-button media-button--icon"
          style={{ fontSize: '0.7rem', fontWeight: 600, padding: '0 8px', gap: 6, display: 'flex', alignItems: 'center', whiteSpace: 'nowrap', width: 'auto', aspectRatio: 'auto', height: 32 }}
          onClick={() => (byTouch.current ? setOpen(!open) : setOpen(true))}
        >
          {phase === 'loading' && <Spinner />}
          {label}
        </button>
      )}
    >
      {!adjust &&
        offered.map((p) => (
          <button key={p.name} type="button" disabled={off} style={item(p === current)} onClick={() => setVolumes(p.volumes)}>
            {p.name}
          </button>
        ))}
      {adjust &&
        shown.map(({ key, name, silent }) => (
          <div key={key} style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '2px 16px', fontSize: '0.8rem', opacity: silent ? 0.4 : 1 }}>
            <span style={{ width: 76, whiteSpace: 'nowrap' }}>{name}</span>
            <Fader
              label={`${name} volume`}
              value={volumes[key]}
              color={COLORS[key]}
              disabled={off || silent}
              onChange={(v) => setVolumes({ [key]: v })}
            />
            <span style={{ width: 44, whiteSpace: 'nowrap', textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{silent ? 'silent' : `${volumes[key]} %`}</span>
          </div>
        ))}
      <button type="button" style={{ ...item(false), opacity: 0.75, borderTop: '1px solid #FFFFFF26', marginTop: 4 }} onClick={() => setAdjust(!adjust)}>
        {adjust ? '‹ Presets' : 'Adjust…'}
      </button>
      {note && <div style={{ fontSize: 11, padding: '4px 16px 6px', maxWidth: 220 }}>{note}</div>}
    </Above>
  )
}
