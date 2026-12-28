// PROTOTYPE, throwaway (#98). Never merge.
// A, "Mixing desk": the volume popover grows into five faders, the main volume first.
import React from 'react'
import { MuteButton, usePlayer } from '@videojs/react'
import { VolumeHighIcon, VolumeLowIcon, VolumeOffIcon } from '../player/VideoSkinIcons'
import { setVolumes, isMix } from './trackEngine'
import { Above, COLORS, Fader, ICONS, Spinner, toggle, useShown } from './parts'

export function VariantA() {
  const { shown, volumes, off, note, phase } = useShown()
  const volume = usePlayer((s) => s.volume)
  const muted = usePlayer((s) => s.muted)
  const setVolume = usePlayer((s) => s.setVolume)
  const toggleMuted = usePlayer((s) => s.toggleMuted)
  const column = { display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8, width: 48, height: 'min(170px, calc(var(--room) - 24px))' }
  const tag = { fontSize: 11, lineHeight: 1, whiteSpace: 'nowrap', opacity: 0.85 }
  const iconButton = { background: 'none', border: 0, color: 'inherit', cursor: 'pointer', padding: 6, display: 'flex' }
  return (
    <Above
      style={{ right: -90, padding: '14px 10px 10px' }}
      button={({ open, setOpen, byTouch }) => (
        <MuteButton
          render={(props) => (
            <button
              type="button"
              {...props}
              className="media-button media-button--icon media-button--mute"
              style={{ position: 'relative' }}
              onClick={(e) => (byTouch.current ? setOpen(!open) : props.onClick?.(e))}
            >
              <VolumeOffIcon className="media-icon media-icon--volume-off" />
              <VolumeLowIcon className="media-icon media-icon--volume-low" />
              <VolumeHighIcon className="media-icon media-icon--volume-high" />
              {!isMix(volumes) && (
                <span style={{ position: 'absolute', top: 5, right: 4, width: 7, height: 7, borderRadius: 7, background: '#FFD54F' }} />
              )}
            </button>
          )}
        />
      )}
    >
      <div style={{ display: 'flex' }}>
        <div style={{ ...column, marginRight: 6, borderRight: '1px solid #FFFFFF26', paddingRight: 6 }}>
          <Fader vertical label="Volume" value={muted ? 0 : Math.round(volume * 100)} onChange={(v) => setVolume(v / 100)} />
          <button type="button" aria-label="Mute" style={iconButton} onClick={() => toggleMuted()}>
            {muted ? <VolumeOffIcon className="media-icon" /> : <VolumeHighIcon className="media-icon" />}
          </button>
          <span style={tag}>{muted ? 'Muted' : 'All'}</span>
        </div>
        {shown.map(({ key, name, silent }) => {
          const Icon = ICONS[key]
          return (
            <div key={key} style={{ ...column, opacity: silent ? 0.4 : 1 }} title={silent ? 'No sound in this clip' : undefined}>
              <Fader
                vertical
                label={`${name} volume`}
                value={volumes[key]}
                color={COLORS[key]}
                meter={phase === 'ready' ? key : null}
                disabled={off || silent}
                onChange={(v) => setVolumes({ [key]: v })}
              />
              <button type="button" aria-label={`Mute ${name}`} disabled={off || silent} style={iconButton} onClick={() => toggle(key, volumes)}>
                <Icon style={{ fontSize: 18, opacity: volumes[key] ? 1 : 0.35 }} />
              </button>
              <span style={tag}>{silent ? 'silent' : name}</span>
            </div>
          )
        })}
      </div>
      {note && (
        <div style={{ fontSize: 11, marginTop: 10, textAlign: 'center', display: 'flex', gap: 6, justifyContent: 'center' }}>
          {phase === 'loading' && <Spinner />} {note}
        </div>
      )}
    </Above>
  )
}
