// What the inbox and the lore text show of a suggestion alike.
import React from 'react'
import { Alert, Box, Typography } from '@mui/material'
import { personName } from '../enrichment/clipContextFormat'
import { day } from './loreModel'
import { bringsFact, openParts, PART_LABELS, partText } from './suggestionModel'
import { faint, Label, link, muted, plainButton } from './LoreParts'
import { FACT_HINT } from './EntryForm'

const NOW_COLOR = '#B2BAC2'
const SUGGESTED_COLOR = '#3EE07F'

export const TextLink = ({ children, sx, ...props }) => (
  <Box component="button" type="button" {...props} sx={{ ...plainButton, color: link, '&:hover': { textDecoration: 'underline' }, ...sx }}>{children}</Box>
)

const Text = ({ title, text, color, chosen, onPick }) => (
  <Box
    {...(onPick && { component: 'button', type: 'button', role: 'radio', 'aria-checked': chosen, onClick: onPick })}
    sx={{
      ...(onPick && plainButton), flex: 1, minWidth: 0, borderRadius: '8px', p: 1.25, bgcolor: `${color}14`,
      outline: chosen ? `2px solid ${color}` : 'none', '&:focus-visible': { outline: '2px solid #3399FF', outlineOffset: '2px' },
    }}
  >
    <Typography component="div" sx={{ fontSize: 12, fontWeight: 700, color, mb: 0.25 }}>{title}</Typography>
    <Typography component="div" sx={{ fontSize: 14, color: 'white', whiteSpace: 'pre-line', overflowWrap: 'anywhere' }}>{text}</Typography>
  </Box>
)

// The parts a change changes, now and suggested. Where an admin edited one since the agent read it,
// one of the two has to be picked. `parts` only some of them.
export const Changes = ({ s, persons, picks, onPick, sideBySide, parts = openParts(s) }) => {
  const by = s.current && personName(s.current.last_change.by)
  return parts.map((part) => {
    const choose = s.choose.includes(part)
    const text = (which, title, value, color) => (
      <Text title={title} text={partText(part, value, persons)} color={color} chosen={choose && picks[part] === which} onPick={choose ? () => onPick(part, which) : null} />
    )
    return (
      <Box key={part} data-testid="lore-change" sx={{ mb: 1.5 }}>
        <Label>{PART_LABELS[part]}</Label>
        {choose && (
          <Typography sx={{ fontSize: 13, color: '#FFDC48', mb: 0.75 }}>
            {by || 'Somebody'} edited this entry on {day(s.current.last_change.at)}, after the agent read it. Pick the text to keep.
          </Typography>
        )}
        <Box role={choose ? 'radiogroup' : undefined} aria-label={choose ? PART_LABELS[part] : undefined} sx={{ display: 'flex', flexDirection: sideBySide ? { xs: 'column', md: 'row' } : 'column', gap: 1 }}>
          {text('now', 'Now', s.now[part], NOW_COLOR)}
          {text('suggested', 'Suggested', s.parts[part], SUGGESTED_COLOR)}
        </Box>
      </Box>
    )
  })
}

const Note = ({ color, children }) => <Typography component="div" sx={{ fontSize: 13, color, mb: 1, overflowWrap: 'anywhere' }}>{children}</Typography>

// Wherever suggestions are accepted: said when one of them brings a fact.
export const FactHint = ({ suggestions }) => bringsFact(suggestions) && <Note color="#FFB74D">{FACT_HINT}</Note>

// What was open changed: `text` says how. `parts` of `thing` are those whose new text the form hides.
export const Newer = ({ text, thing, parts, onClose }) => (
  <Alert severity="info" onClose={onClose} sx={{ mb: 1.5 }}>
    {text}
    {parts.length > 0 && ' Your edits are still in the form. The new text there:'}
    {parts.map((key) => {
      const value = key === 'persons' ? thing.persons.map((p) => p.name).join(', ') : partText(key, thing[key], [])
      return <Box key={key} sx={{ mt: 0.5, whiteSpace: 'pre-line', overflowWrap: 'anywhere' }}>{PART_LABELS[key] || PART_LABELS.person_ids}: {value || 'None'}</Box>
    })}
  </Alert>
)

// What has to be known before judging. `onOpen({of: 'entry' | 'suggestion', id})` goes to another one.
export const Notes = ({ s, controls, onOpen }) => {
  const { card } = controls
  const name = (other) =>
    other.name ? <TextLink onClick={() => onOpen(other)} sx={{ color: 'inherit', textDecoration: 'underline' }}>&quot;{other.name}&quot;</TextLink> : 'something that is gone by now'
  return (
    <>
      {card.notice && <Newer text={card.notice.text} thing={s} parts={card.notice.parts} onClose={controls.closeNotice} />}
      {!card.draft && <FactHint suggestions={[s]} />}
      {s.came_back && (
        <Note color="#CE93D8">
          Dismissed as &quot;not yet&quot; on {day(s.came_back.dismissed_at)} by {personName(s.came_back.dismissed_by) || 'a deleted account'}. It is back because of what is marked new.
        </Note>
      )}
      {s.differs_from.map((other) => (
        <Note key={other.id} color="#FFDC48">Overlaps {name(other)}. The agent says why they differ: {other.why}</Note>
      ))}
      {s.same_as && (
        <Note color="#FF99A2">
          {s.same_as.deleted ? <>Said the same as &quot;{s.same_as.name}&quot;, which is gone by now.</> : <>Says the same as {name({ of: 'entry', ...s.same_as })}, which stays.</>}
        </Note>
      )}
    </>
  )
}

export const Reason = ({ s }) => (
  <>
    <Label sx={{ mt: 1.5 }}>Why the agent suggests it</Label>
    <Typography sx={{ fontSize: 14, color: muted, whiteSpace: 'pre-line', overflowWrap: 'anywhere' }}>{s.reason}</Typography>
  </>
)

export const Blocked = ({ controls }) => controls.blocked && <Typography role="status" sx={{ fontSize: 13, color: '#FFDC48' }}>{controls.blocked}</Typography>

export const EmptyBox = ({ children }) => <Typography sx={{ textAlign: 'center', color: faint, py: 8 }}>{children}</Typography>
