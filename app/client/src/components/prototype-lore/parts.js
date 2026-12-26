// PROTOTYPE (fireshare-highlights #180), throwaway. Small pieces the three variants share; the
// layouts are theirs.
import React from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { Alert, Autocomplete, Box, Button, Chip, IconButton, TextField, ToggleButton, ToggleButtonGroup, Tooltip, Typography } from '@mui/material'
import CloseIcon from '@mui/icons-material/Close'
import OpenInNewIcon from '@mui/icons-material/OpenInNew'
import PlayArrowIcon from '@mui/icons-material/PlayArrow'
import { inputSx } from '../../common/modalStyles'
import { clipCount, day, entryOf, fmt, judge, nights, problem, subject, useLore } from './store'

export const KINDS = {
  person: { label: 'Person', plural: 'Names', color: '#4FC3F7' },
  fact: { label: 'Fact', plural: 'Facts', color: '#FFB74D' },
  gag: { label: 'Gag', plural: 'Gags', color: '#F06292' },
  word: { label: 'Word', plural: 'Words', color: '#81C784' },
}
export const TYPES = {
  new: { label: 'New', color: '#3EE07F' },
  change: { label: 'Change', color: '#FFDC48' },
  remove: { label: 'Remove', color: '#FF7A86' },
}
export const muted = '#FFFFFFB3'
export const faint = '#FFFFFF80'

export const Tag = ({ color, children, solid }) => (
  <Box component="span" sx={{ display: 'inline-block', fontSize: 11, fontWeight: 700, lineHeight: '18px', px: 0.75, borderRadius: '4px', color: solid ? '#041223' : color, bgcolor: solid ? color : `${color}22`, whiteSpace: 'nowrap' }}>
    {children}
  </Box>
)
export const KindTag = ({ kind }) => <Tag color={KINDS[kind].color}>{KINDS[kind].label}</Tag>
export const typeLabel = (s) => (s.returned ? 'Came back' : TYPES[s.type].label)
export const TypeTag = ({ s }) => <Tag color={s.returned ? '#CE93D8' : TYPES[s.type].color}>{typeLabel(s)}</Tag>
export const Label = ({ children, sx }) => <Typography sx={{ fontSize: 12, color: faint, fontWeight: 600, mb: 0.5, ...sx }}>{children}</Typography>

export const Spellings = ({ body }) => (
  <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, alignItems: 'center' }}>
    {body.spellings.map((s) => <Chip key={s} size="small" label={s} sx={{ bgcolor: '#FFFFFF1A' }} />)}
    {body.misheard.map((s) => (
      <Tooltip key={`m${s}`} title="How speech recognition writes it wrong"><Chip size="small" variant="outlined" label={s} sx={{ color: faint, borderStyle: 'dashed' }} /></Tooltip>
    ))}
    {!body.spellings.length && !body.misheard.length && <Typography sx={{ fontSize: 13, color: faint }}>None</Typography>}
  </Box>
)

// ---- the player ----
let volume = 0.4
export const usePlayer = () => {
  const [cue, setCue] = React.useState(null) // {clip, t, c, n}
  const play = React.useCallback((c) => setCue((p) => ({ clip: c.clip, t: c.t, c, n: (p?.n || 0) + 1 })), [])
  const show = React.useCallback((c) => setCue(c ? { clip: c.clip, t: c.t, c, n: 0 } : null), [])
  return { cue, play, show, stop: () => setCue(null) }
}
export const ClipVideo = ({ cue, sx, onPast, pastSeconds = 7 }) => {
  const ref = React.useRef(null)
  const told = React.useRef(false)
  const start = Math.max(0, (cue?.t || 0) - 1.5)
  React.useEffect(() => {
    const v = ref.current
    if (!v || !cue) return
    told.current = false
    v.volume = volume
    const go = () => {
      v.currentTime = start
      if (cue.n > 0) v.play().catch(() => {})
    }
    if (v.readyState >= 1) go()
    else v.addEventListener('loadedmetadata', go, { once: true })
  }, [cue, start])
  if (!cue) return null
  return (
    <Box
      component="video"
      ref={ref}
      key={cue.clip}
      src={`/api/video?id=${cue.clip}`}
      poster={`/api/video/poster?id=${cue.clip}`}
      controls
      preload="metadata"
      onVolumeChange={(e) => (volume = e.target.volume)}
      onTimeUpdate={(e) => {
        if (onPast && !told.current && !e.target.paused && e.target.currentTime > start + pastSeconds) {
          told.current = true
          onPast()
        }
      }}
      onEnded={() => onPast && !told.current && onPast()}
      sx={{ display: 'block', width: '100%', bgcolor: '#000', borderRadius: '8px', ...sx }}
    />
  )
}

export const Citation = ({ c, onPlay, active, onRemove, hotkey }) => {
  const st = useLore()
  const clip = st.clips[c.clip] || {}
  return (
    <Box
      onClick={() => onPlay(c)}
      sx={{ display: 'flex', gap: 1, alignItems: 'flex-start', px: 1, py: 0.75, borderRadius: '8px', cursor: 'pointer', bgcolor: active ? '#3399FF26' : 'transparent', '&:hover': { bgcolor: active ? '#3399FF26' : '#FFFFFF0D' } }}
    >
      <Box sx={{ display: 'flex', alignItems: 'center', color: active ? '#66B2FF' : muted, minWidth: 58, fontSize: 13, fontVariantNumeric: 'tabular-nums' }}>
        <PlayArrowIcon sx={{ fontSize: 18 }} /> {fmt(c.t)}
      </Box>
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Typography sx={{ fontSize: 14, color: 'white', lineHeight: 1.4 }}>
          „{c.quote}“ {c.fresh && <Tag color="#3EE07F">new clip</Tag>} {c.from === 'summary' && <Tag color="#B2BAC2">from summary</Tag>}
        </Typography>
        <Typography noWrap sx={{ fontSize: 12, color: faint }}>
          {clip.title} · {clip.night && day(clip.night)}{c.by === 'agent' ? ' · added by the agent' : ''}
        </Typography>
      </Box>
      {hotkey && <Typography sx={{ fontSize: 11, color: faint }}>{hotkey}</Typography>}
      <Tooltip title="Open the clip's page">
        <IconButton component={RouterLink} to={`/watch/${c.clip}${c.t != null ? `?t=${c.t}` : ''}`} size="small" onClick={(e) => e.stopPropagation()} sx={{ p: 0.25, color: faint }}><OpenInNewIcon sx={{ fontSize: 15 }} /></IconButton>
      </Tooltip>
      {onRemove && (
        <Tooltip title="Wrong clip: remove it. The agent won't add it again.">
          <IconButton size="small" onClick={(e) => { e.stopPropagation(); onRemove(c) }} sx={{ p: 0.25, color: faint }}><CloseIcon sx={{ fontSize: 16 }} /></IconButton>
        </Tooltip>
      )}
    </Box>
  )
}

export const Words = ({ words }) =>
  (words || []).map((w) => (
    <Box key={w.text} sx={{ borderRadius: '8px', bgcolor: '#CE93D81A', px: 1.5, py: 1 }}>
      <Typography sx={{ fontSize: 14, color: 'white' }}>„{w.text}“</Typography>
      <Typography sx={{ fontSize: 12, color: '#CE93D8' }}>Written by a human in the {w.from} for {w.of}, {day(w.at)}</Typography>
    </Box>
  ))

export const evidenceLine = (st, b, words) => {
  const n = clipCount(b.citations)
  if (!n) return words?.length ? 'No clip, a human wrote it' : 'No clips'
  return `${n} ${n === 1 ? 'clip' : 'clips'}, ${nights(st, b.citations)} ${nights(st, b.citations) === 1 ? 'night' : 'nights'}`
}

// ---- editing an entry ----
const Words2 = ({ label, value, onChange, helperText }) => (
  <Autocomplete
    multiple freeSolo autoSelect options={[]} value={value} onChange={(_, v) => onChange([...new Set(v.map((x) => x.trim()).filter(Boolean))])}
    renderInput={(p) => <TextField {...p} label={label} size="small" helperText={helperText} sx={inputSx} />}
  />
)
export const EntryForm = ({ value, onChange, withKind = true, parts }) => {
  const st = useLore()
  const up = (k) => (v) => onChange({ ...value, [k]: v })
  const has = (k) => !parts || parts.includes(k)
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.75, pt: 1 }}>
      {withKind && has('kind') && (
        <ToggleButtonGroup exclusive size="small" value={value.kind} onChange={(_, v) => v && up('kind')(v)}>
          {Object.entries(KINDS).map(([k, d]) => <ToggleButton key={k} value={k} sx={{ px: 2, py: 0.5 }}>{d.label}</ToggleButton>)}
        </ToggleButtonGroup>
      )}
      {has('name') && <TextField label="Name" size="small" value={value.name} onChange={(e) => up('name')(e.target.value)} sx={inputSx} />}
      {has('explanation') && (
        <TextField label="Explanation" size="small" multiline minRows={2} value={value.explanation} onChange={(e) => up('explanation')(e.target.value)} sx={inputSx}
          helperText={value.kind === 'fact' ? 'Facts reach Gemini, and so perhaps the summaries every friend can read.' : undefined} />
      )}
      {has('spellings') && (
        <Words2 label="Spellings" value={value.spellings} onChange={up('spellings')}
          helperText={value.kind === 'gag' ? 'Not sent to speech recognition. Does the gag use a made-up word? Add that as a Word.' : 'Sent to speech recognition as Lore Terms.'} />
      )}
      {has('misheard') && <Words2 label="Misheard as" value={value.misheard} onChange={up('misheard')} />}
      {has('persons') && (
        <Autocomplete multiple options={st.persons} value={value.persons} onChange={(_, v) => up('persons')(v)}
          renderInput={(p) => <TextField {...p} label="About" size="small" sx={inputSx} />} />
      )}
    </Box>
  )
}
export const EMPTY = { kind: 'gag', name: '', explanation: '', spellings: [], misheard: [], persons: [], citations: [] }

// ---- old and new ----
const PART = { explanation: 'Explanation', spellings: 'Spellings', misheard: 'Misheard as', name: 'Name', persons: 'About', kind: 'Kind' }
export const show = (v) => (Array.isArray(v) ? v.join(', ') || 'none' : v || 'none')
export const conflicted = (s) => {
  const e = entryOf(s)
  return e ? Object.keys(s.changes || {}).filter((k) => show(e[k]) !== show(s.changes[k].old)) : []
}
export const Changes = ({ s, picks, setPick, sideBySide }) => {
  const e = entryOf(s)
  const clash = conflicted(s)
  if (!e) return null
  return Object.entries(s.changes).map(([k, c]) => {
    const isClash = clash.includes(k)
    const box = (which, title, text, color) => {
      const chosen = !isClash || (picks[k] || null) === which
      return (
        <Box
          onClick={isClash ? () => setPick(k, which) : undefined}
          sx={{ flex: 1, borderRadius: '8px', p: 1.25, bgcolor: `${color}14`, outline: isClash && chosen ? `2px solid ${color}` : 'none', cursor: isClash ? 'pointer' : 'default' }}
        >
          <Typography sx={{ fontSize: 12, fontWeight: 700, color, mb: 0.25 }}>{title}</Typography>
          <Typography sx={{ fontSize: 14, color: 'white' }}>{show(text)}</Typography>
        </Box>
      )
    }
    return (
      <Box key={k} sx={{ mb: 1.5 }}>
        <Label>{PART[k]}</Label>
        {isClash && <Typography sx={{ fontSize: 13, color: '#FFDC48', mb: 0.75 }}>{e.changedBy} edited this on {day(e.changedAt)}, after the agent read it. Pick the text to keep.</Typography>}
        <Box sx={{ display: 'flex', flexDirection: sideBySide ? { xs: 'column', md: 'row' } : 'column', gap: 1 }}>
          {box('mine', isClash ? `Now, by ${e.changedBy}` : 'Now', e[k], '#B2BAC2')}
          {box('agent', 'Suggested', c.new, '#3EE07F')}
        </Box>
      </Box>
    )
  })
}

// ---- judging one, whatever it looks like ----
export const useJudge = (s, onDone) => {
  const [draft, setDraft] = React.useState(null)
  const [picks, setPicks] = React.useState({})
  const [notice, setNotice] = React.useState(null)
  React.useEffect(() => { setDraft(null); setPicks({}); setNotice(null) }, [s?.id])
  const undecided = s && s.type === 'change' && !draft ? conflicted(s).filter((k) => !picks[k]) : []
  const blocked = draft ? problem(draft) : undecided.length ? 'Pick one of the two texts first.' : null
  const run = (verdict) => {
    if (!s || (verdict === 'accept' && blocked)) return
    const r = judge(s.id, verdict, { body: verdict === 'accept' ? draft : null, picks })
    if (r === 'changed') { setDraft(null); return setNotice('The agent added to this suggestion while you had it open. This is the new version.') }
    onDone && onDone(verdict, r === 'gone' ? 'Another admin (nico) already accepted this one. Your verdict was not used.' : null)
  }
  const edit = () => {
    const base = subject(s)
    const parts = s.type === 'change' ? Object.fromEntries(Object.entries(s.changes).filter(([k]) => picks[k] !== 'mine').map(([k, c]) => [k, c.new])) : {}
    setDraft(draft ? null : { ...base, ...parts, citations: base.citations })
  }
  return { draft, setDraft, picks, setPick: (k, v) => setPicks({ ...picks, [k]: v }), notice, blocked, edit, accept: () => run('accept'), notyet: () => run('notyet'), never: () => run('never') }
}
export const acceptLabel = (s, draft) => (s.type === 'remove' ? 'Remove the entry' : draft ? 'Accept with edits' : s.type === 'change' ? 'Accept change' : 'Accept')

export const Notes = ({ s, j }) => {
  const e = s.type === 'remove' ? entryOf({ entry: s.sameAs }) : null
  const other = s.overlap && subject({ type: 'new', body: null, ...findS(s.overlap.id) })
  return (
    <>
      {s.type !== 'remove' && (j?.draft || subject(s)).kind === 'fact' && <Typography sx={{ fontSize: 13, color: '#FFB74D', mb: 1 }}>Once accepted, a fact reaches Gemini, and so perhaps the summaries every friend can read.</Typography>}
      {j?.notice && <Alert severity="info" sx={{ mb: 1.5 }}>{j.notice}</Alert>}
      {s.returned && <Typography sx={{ fontSize: 13, color: '#CE93D8', mb: 1 }}>Dismissed as "not yet" on {day(s.returned.dismissed)}. It is back because of the clips marked new.</Typography>}
      {e && <Typography sx={{ fontSize: 13, color: '#FF99A2', mb: 1 }}>Says the same as "{e.name}", which stays.</Typography>}
      {other && <Typography sx={{ fontSize: 13, color: '#FFDC48', mb: 1 }}>Overlaps "{other.name}". The agent says why they differ: {s.overlap.why}</Typography>}
    </>
  )
}
let all = []
export const useAll = () => { all = useLore().suggestions; return all }
const findS = (id) => all.find((x) => x.id === id) || { body: { name: id } }

export const useKeys = (map, on = true) => {
  const ref = React.useRef(map)
  ref.current = map
  React.useEffect(() => {
    if (!on) return undefined
    const fn = (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey || e.target.closest?.('input,textarea,[contenteditable]')) return
      const f = ref.current[e.key] || (/^[1-9]$/.test(e.key) && ref.current.digit && (() => ref.current.digit(Number(e.key))))
      if (f) { e.preventDefault(); f() }
    }
    window.addEventListener('keydown', fn)
    return () => window.removeEventListener('keydown', fn)
  }, [on])
}
export const Key = ({ children }) => <Box component="kbd" sx={{ fontFamily: 'inherit', fontSize: 11, opacity: 0.65, ml: 0.75 }}>{children}</Box>
export const btn = { ml: 0, px: 1.5, py: 0.75 }
export const EmptyBox = ({ children, action }) => (
  <Box sx={{ textAlign: 'center', color: muted, py: 8 }}>
    <Typography>{children}</Typography>
    {action}
  </Box>
)
export { Button }
