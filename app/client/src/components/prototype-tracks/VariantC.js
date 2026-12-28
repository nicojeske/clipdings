// PROTOTYPE, throwaway (#98). Never merge.
// C, "Channel strip": always in sight on the page, below the video. The player itself stays as it is.
import React from 'react'
import { Box } from '@mui/material'
import { FULL, isMix, setVolumes } from './trackEngine'
import { COLORS, Fader, ICONS, Spinner, toggle, useShown } from './parts'

export function VariantC() {
  const { shown, volumes, off, note, phase, tracks } = useShown()
  if (!tracks.length) return null
  return (
    <Box sx={{ flexShrink: 0, bgcolor: '#071A30', borderTop: '1px solid #FFFFFF14', px: { xs: 2, sm: 3 }, py: 1 }}>
      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr 1fr', md: `repeat(${shown.length}, 1fr)` }, columnGap: { xs: 2, md: 4 }, rowGap: 0.5 }}>
        {shown.map(({ key, name, silent }) => {
          const Icon = ICONS[key]
          const on = volumes[key] > 0 && !silent
          return (
            <Box key={key} sx={{ display: 'flex', alignItems: 'center', gap: 1.25, opacity: silent ? 0.4 : 1, minWidth: 0 }}>
              <Box
                component="button"
                type="button"
                disabled={off || silent}
                onClick={() => toggle(key, volumes)}
                sx={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 0.75,
                  height: 32,
                  px: 1.25,
                  borderRadius: 4,
                  border: `1px solid ${on ? COLORS[key] : '#FFFFFF33'}`,
                  bgcolor: on ? `${COLORS[key]}26` : 'transparent',
                  color: on ? 'white' : '#FFFFFF77',
                  fontSize: 12,
                  fontWeight: 600,
                  cursor: 'pointer',
                  whiteSpace: 'nowrap',
                  textDecoration: on || silent ? 'none' : 'line-through',
                }}
              >
                <Icon sx={{ fontSize: 16, color: on ? COLORS[key] : 'inherit' }} /> {name}
              </Box>
              {silent ? (
                <Box sx={{ fontSize: 12, color: '#FFFFFF99' }}>silent</Box>
              ) : (
                <Fader
                  label={`${name} volume`}
                  value={volumes[key]}
                  color={COLORS[key]}
                  meter={phase === 'ready' ? key : null}
                  disabled={off}
                  onChange={(v) => setVolumes({ [key]: v })}
                />
              )}
            </Box>
          )
        })}
      </Box>
      {(note || !isMix(volumes)) && (
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, fontSize: 12, color: '#FFFFFF99', pt: 0.5 }}>
          {phase === 'loading' && <Spinner />}
          {note}
          {!isMix(volumes) && !off && (
            <Box component="button" type="button" onClick={() => setVolumes(FULL)} sx={{ ml: 'auto', bgcolor: 'transparent', border: 0, color: '#90CAF9', fontSize: 12, cursor: 'pointer' }}>
              Reset
            </Box>
          )}
        </Box>
      )}
    </Box>
  )
}
