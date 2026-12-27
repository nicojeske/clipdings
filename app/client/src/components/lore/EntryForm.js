import React from 'react'
import { Autocomplete, Box, Button, TextField, ToggleButton, ToggleButtonGroup, Typography } from '@mui/material'
import { inputSx } from '../../common/modalStyles'
import { KINDS, problem } from './loreModel'
import { btn } from './LoreParts'

// Said where a fact is written, and where one is accepted.
export const FACT_HINT = 'Facts reach Gemini, and so perhaps the summaries every friend can read.'
export const GAG_SPELLINGS_HINT = 'Not sent to speech recognition. Does the gag use a made-up word? Add that as a Word.'
const SPELLINGS_HINT = 'Sent to speech recognition as Lore Terms.'

const Texts = ({ label, value, onChange, helperText }) => (
  <Autocomplete
    multiple freeSolo autoSelect options={[]} value={value}
    onChange={(_, v) => onChange([...new Set(v.map((x) => x.trim()).filter(Boolean))])}
    renderInput={(p) => <TextField {...p} label={label} size="small" helperText={helperText} sx={inputSx} />}
  />
)

// The parts of an entry. `value` is a draft (loreModel.js), `persons` all there are to pick from.
export const EntryForm = ({ value, onChange, persons }) => {
  const set = (part) => (v) => onChange({ ...value, [part]: v })
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.75 }}>
      <ToggleButtonGroup exclusive size="small" value={value.kind} onChange={(_, v) => v && set('kind')(v)} aria-label="Kind" sx={{ alignSelf: 'flex-start' }}>
        {Object.entries(KINDS).map(([kind, { label }]) => <ToggleButton key={kind} value={kind} sx={{ px: { xs: 1.5, sm: 2 }, py: 0.5 }}>{label}</ToggleButton>)}
      </ToggleButtonGroup>
      <TextField label="Name" size="small" value={value.name} onChange={(e) => set('name')(e.target.value)} sx={inputSx} />
      <TextField
        label="Explanation" size="small" multiline minRows={2} value={value.explanation} onChange={(e) => set('explanation')(e.target.value)}
        helperText={value.kind === 'fact' ? FACT_HINT : undefined} sx={inputSx}
      />
      <Texts label="Spellings" value={value.spellings} onChange={set('spellings')} helperText={value.kind === 'gag' ? GAG_SPELLINGS_HINT : SPELLINGS_HINT} />
      <Texts label="Misheard as" value={value.misheard} onChange={set('misheard')} />
      <Autocomplete
        multiple options={persons} value={value.persons} onChange={(_, v) => set('persons')(v)}
        getOptionLabel={(p) => p.name} isOptionEqualToValue={(a, b) => a.id === b.id}
        renderInput={(p) => <TextField {...p} label="About" size="small" sx={inputSx} />}
      />
    </Box>
  )
}

// The form with Save and Cancel, in the text. `onSave` gives something true once it is saved;
// until then the draft stays. `newer`: what to say about a newer version, in view as soon as it is
// there. `children`: more buttons.
export const EntryEditor = ({ draft, onChange, persons, onSave, onCancel, newer, children }) => {
  const [tried, setTried] = React.useState(false)
  const [saving, setSaving] = React.useState(false)
  const box = React.useRef(null)
  const wrong = problem(draft)
  React.useEffect(() => {
    box.current.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [])
  const top = React.useRef(null)
  const isNewer = Boolean(newer)
  React.useEffect(() => {
    if (isNewer) top.current.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [isNewer])
  const save = async () => {
    setTried(true)
    if (wrong || saving) return
    setSaving(true)
    if (!(await onSave())) setSaving(false)
  }
  return (
    <Box ref={box} sx={{ my: 1, p: 2, bgcolor: '#FFFFFF0D', borderRadius: '10px' }}>
      <Box ref={top} sx={{ scrollMarginTop: 80 }}>{newer}</Box>
      <EntryForm value={draft} onChange={onChange} persons={persons} />
      <Box sx={{ display: 'flex', gap: 1, mt: 2, alignItems: 'center', flexWrap: 'wrap' }}>
        <Button variant="contained" disabled={saving} onClick={save} sx={btn}>Save</Button>
        <Button color="inherit" onClick={onCancel} sx={btn}>Cancel</Button>
        {tried && wrong && <Typography role="alert" sx={{ fontSize: 13, color: '#FFDC48' }}>{wrong}</Typography>}
        {children}
      </Box>
    </Box>
  )
}
