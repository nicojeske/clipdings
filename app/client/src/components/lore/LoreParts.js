// Small pieces the lore page and the clip's page share.
import React from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { Box, Button, Chip, CircularProgress, IconButton, Tooltip, Typography } from '@mui/material'
import CloseIcon from '@mui/icons-material/Close'
import OpenInNewIcon from '@mui/icons-material/OpenInNew'
import PlayArrowIcon from '@mui/icons-material/PlayArrow'
import { citationLabel, cueOfWords, day, KINDS, playFrom, watchPath, wordsOrigin } from './loreModel'
import { typeOf } from './suggestionModel'

export const muted = '#FFFFFFB3'
export const faint = '#FFFFFF80'
export const NEW_COLOR = '#3EE07F'
export const danger = '#FF7A86' // the theme's red is too dark to read on these pages
export const btn = { ml: 0, px: 1.5, py: 0.75 }
export const link = '#66B2FF'

// A real button without a button's looks, for rows and words that can be clicked.
export const plainButton = {
  appearance: 'none', border: 0, m: 0, p: 0, bgcolor: 'transparent', color: 'inherit', font: 'inherit', textAlign: 'left', cursor: 'pointer',
  '&:focus-visible': { outline: '2px solid #3399FF', outlineOffset: '-2px' },
}

export const Tag = ({ color, children }) => (
  <Box component="span" sx={{ display: 'inline-block', fontSize: 11, fontWeight: 700, lineHeight: '18px', px: 0.75, borderRadius: '4px', color, bgcolor: `${color}22`, whiteSpace: 'nowrap' }}>
    {children}
  </Box>
)
export const TypeTag = ({ s }) => <Tag color={typeOf(s).color}>{typeOf(s).label}</Tag>
// Its children, and a spinner in their place while `on`. Most things are stored before it shows.
export const Saving = ({ on, children }) => (
  <Box component="span" aria-busy={Boolean(on)} sx={{ position: 'relative', display: 'inline-flex', alignItems: 'center' }}>
    <Box component="span" sx={{ display: 'inline-flex', alignItems: 'center', ...(on && { opacity: 0, transition: 'opacity 0s 150ms' }) }}>{children}</Box>
    {on && (
      <Box component="span" role="status" aria-label="Saving" sx={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', animation: 'lore-saving 0s 150ms both', '@keyframes lore-saving': { from: { opacity: 0 }, to: { opacity: 1 } } }}>
        <CircularProgress size={16} color="inherit" />
      </Box>
    )}
  </Box>
)
// The key that does the same; not on a phone, which has none.
export const Key = ({ children }) => <Box component="kbd" aria-hidden sx={{ display: { xs: 'none', sm: 'inline' }, fontFamily: 'inherit', fontSize: 11, opacity: 0.65, ml: 0.75 }}>{children}</Box>
export const KindTag = ({ kind }) => <Tag color={KINDS[kind].color}>{KINDS[kind].label}</Tag>
export const Label = ({ children, sx }) => <Typography sx={{ fontSize: 12, color: faint, fontWeight: 600, mb: 0.5, ...sx }}>{children}</Typography>

export const Spellings = ({ spellings, misheard }) => (
  <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, alignItems: 'center' }}>
    {spellings.map((s) => <Chip key={s} size="small" label={s} sx={{ bgcolor: '#FFFFFF1A' }} />)}
    {misheard.map((s) => (
      <Tooltip key={s} title="How speech recognition writes it wrong">
        <Chip size="small" variant="outlined" label={s} sx={{ color: faint, borderStyle: 'dashed' }} />
      </Tooltip>
    ))}
  </Box>
)

// The question before something that takes more than a click to bring back, in place of what was clicked.
export const Confirm = ({ children, yes, onYes, onNo }) => (
  <Box role="alertdialog" aria-label={yes} sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap', borderRadius: '8px', bgcolor: '#FF7A861A', px: 1.5, py: 1 }}>
    <Typography sx={{ fontSize: 13, color: 'white', flex: '1 1 150px' }}>{children}</Typography>
    <Button size="small" color="inherit" autoFocus onClick={onYes} sx={{ ml: 0, color: danger }}>{yes}</Button>
    <Button size="small" color="inherit" onClick={onNo} sx={{ ml: 0 }}>Keep</Button>
  </Box>
)
export const ConfirmRemoveClip = ({ onYes, onNo }) => (
  <Confirm yes="Remove clip" onYes={onYes} onNo={onNo}>Doesn&apos;t this clip show the gag? The agent won&apos;t add it again.</Confirm>
)

const iconSx = { p: 0.25, color: faint }

// Reading the lore again gives new objects, so a cue is known by what it holds.
const isPlaying = (cue, clip, c) =>
  Boolean(cue) && cue.clip.video_id === clip.video_id && cue.citation.time === c.time && cue.citation.quote === c.quote

const OpenClip = ({ to }) => (
  <Tooltip title="Open the clip's page">
    <IconButton component={RouterLink} to={to} size="small" aria-label="Open the clip's page" sx={iconSx}><OpenInNewIcon sx={{ fontSize: 15 }} /></IconButton>
  </Tooltip>
)

const clipLine = (clip) => `${clip.title || 'Untitled'} · ${day(clip.recorded_at || clip.uploaded_at)}`

// A clip an entry lists, with its quotes; a click on one plays it. `playing` is what the
// player is at (a cue). `onRemove` only where the clip can be removed, `onStrike` where it can be
// struck out of what is accepted (`struck`: it is). `firstKey`: the number key of the first quote.
export const ClipCitations = ({ clip, onPlay, playing, onRemove, onStrike, struck, firstKey }) => {
  const [asking, setAsking] = React.useState(false)
  const first = clip.citations[0]
  const leftOut = struck && { opacity: 0.5, textDecoration: 'line-through' }
  return (
    <Box data-testid="lore-clip" sx={{ mb: 0.5 }}>
      {clip.citations.map((c, i) => {
        const active = isPlaying(playing, clip, c)
        const cut = playFrom(c, clip.trim) === null
        return (
          <Box
            key={i} component="button" type="button" disabled={cut} onClick={() => onPlay(clip, c)}
            title={cut ? 'This part was trimmed off the clip' : undefined}
            sx={{
              ...plainButton, display: 'flex', gap: 1, alignItems: 'flex-start', width: '100%', px: 1, pt: 0.75, pb: 0.25, borderRadius: '8px',
              bgcolor: active ? '#3399FF26' : 'transparent', '&:hover': { bgcolor: active ? '#3399FF26' : '#FFFFFF0D' }, ...leftOut,
              '&:disabled': { opacity: 0.5, cursor: 'default' },
            }}
          >
            <Box component="span" sx={{ display: 'flex', alignItems: 'center', color: active ? '#66B2FF' : muted, minWidth: 58, fontSize: 13, fontVariantNumeric: 'tabular-nums' }}>
              <PlayArrowIcon sx={{ fontSize: 18 }} /> {citationLabel(c)}
            </Box>
            <Typography component="span" sx={{ flex: 1, minWidth: 0, fontSize: 14, color: 'white', lineHeight: 1.4, overflowWrap: 'anywhere' }}>
              „{c.quote}“ {i === 0 && clip.new && <Tag color={NEW_COLOR}>new clip</Tag>} {c.source === 'summary' && <Tag color="#B2BAC2">from summary</Tag>}
            </Typography>
            {firstKey + i <= 9 && <Key>{firstKey + i}</Key>}
          </Box>
        )
      })}
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, pl: '74px', pr: 1 }}>
        <Typography noWrap sx={{ fontSize: 12, color: faint, flex: 1, minWidth: 0, ...leftOut }}>
          {clipLine(clip)}
          {clip.added_at && ` · added by the agent, ${day(clip.added_at)}`}
        </Typography>
        <OpenClip to={watchPath(clip.video_id, first, clip.trim)} />
        {onStrike && (
          <Button size="small" color="inherit" onClick={() => onStrike(clip)} sx={{ ml: 0, py: 0, minWidth: 0, fontSize: 12, color: faint }}>{struck ? 'Put back' : 'Leave out'}</Button>
        )}
        {onRemove && (
          <Tooltip title="Wrong clip: remove it. The agent won't add it again.">
            <IconButton size="small" onClick={() => setAsking(true)} aria-label="Remove this clip" sx={iconSx}><CloseIcon sx={{ fontSize: 16 }} /></IconButton>
          </Tooltip>
        )}
      </Box>
      {asking && <Box sx={{ mt: 0.5 }}><ConfirmRemoveClip onYes={() => onRemove(clip)} onNo={() => setAsking(false)} /></Box>}
    </Box>
  )
}

// A human's words, and the clip they are about, which a click plays.
export const HumanWords = ({ words, onPlay, playing }) =>
  words.map((w, i) => {
    const cue = cueOfWords(w)
    const active = cue && isPlaying(playing, cue.clip, cue.citation)
    return (
      <Box key={i} data-testid="human-words" sx={{ borderRadius: '8px', bgcolor: '#CE93D81A', px: 1.5, py: 1, mb: 0.5 }}>
        <Typography sx={{ fontSize: 14, color: 'white', overflowWrap: 'anywhere' }}>„{w.text}“ {w.new && <Tag color={NEW_COLOR}>new</Tag>}</Typography>
        <Typography sx={{ fontSize: 12, color: '#CE93D8' }}>{wordsOrigin(w)}</Typography>
        {cue && (
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, mt: 0.25 }}>
            <Box
              component="button" type="button" title="Play the clip these words are about" onClick={() => onPlay(cue.clip, cue.citation)}
              sx={{ ...plainButton, display: 'flex', alignItems: 'center', gap: 0.5, flex: 1, minWidth: 0, fontSize: 12, color: active ? link : muted, '&:hover': { color: link } }}
            >
              <PlayArrowIcon sx={{ fontSize: 18 }} />
              <Typography component="span" noWrap sx={{ fontSize: 12, minWidth: 0 }}>{clipLine(cue.clip)}</Typography>
            </Box>
            <OpenClip to={watchPath(cue.clip.video_id, cue.citation, cue.clip.trim)} />
          </Box>
        )}
      </Box>
    )
  })
