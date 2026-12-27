import React from 'react'
import { Box, Button, Typography } from '@mui/material'
import { personName } from '../enrichment/clipContextFormat'
import { day } from './loreModel'
import { gistOf, isDismissed } from './suggestionModel'
import { faint, KindTag, muted, Saving, TypeTag } from './LoreParts'
import { EmptyBox, FactHint } from './SuggestionParts'

const GROUPS = [
  { state: 'not_yet', title: 'Not yet', hint: 'Come back with later evidence.' },
  { state: 'never', title: 'Never', hint: 'Stay away, also when the agent finds more.' },
]

// `hint`: what to know before accepting it.
const Line = ({ thing, done, text, hint, linked, tag, children }) => {
  const row = React.useRef(null)
  React.useEffect(() => {
    if (linked) row.current.scrollIntoView({ block: 'center' })
  }, [linked])
  return (
    <Box
      ref={row} data-testid="dismissed" aria-current={linked ? 'true' : undefined}
      sx={{ display: 'flex', columnGap: 1, rowGap: 0.5, alignItems: 'center', flexWrap: { xs: 'wrap', sm: 'nowrap' }, py: 0.75, px: 1, borderTop: '1px solid #FFFFFF14', bgcolor: linked ? '#3399FF1F' : 'transparent' }}
    >
      <Box sx={{ flex: '1 1 220px', minWidth: 0 }}>
        <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
          <KindTag kind={thing.kind} />
          <Typography noWrap sx={{ fontSize: 14, fontWeight: 600, minWidth: 0 }}>{thing.name}</Typography>
          {tag}
        </Box>
        {text && <Typography noWrap title={text} sx={{ fontSize: 13, color: muted }}>{text}</Typography>}
        <Typography noWrap sx={{ fontSize: 12, color: faint }}>{done}</Typography>
        {hint}
      </Box>
      {children}
    </Box>
  )
}

const small = { ml: 0, whiteSpace: 'nowrap' }
const byWhom = (what, { by, at }) => `${what} by ${personName(by) || 'a deleted account'}, ${day(at)}`

// What was dismissed, with who and when, the last one first. An entry deleted by hand counts as
// "never" and can only be taken back. `linked`: the id a link asked for.
const DismissedView = ({ lore, judging, linked }) => {
  const dismissed = lore.suggestions.filter(isDismissed)
  if (!dismissed.length && !lore.deletedEntries.length) return <EmptyBox>Nothing dismissed.</EmptyBox>
  const line = (s) => {
    const gone = s.type !== 'new' && !s.current
    const canAccept = !gone && !s.choose.length
    return {
      at: s.judged.at,
      row: (
        <Line key={s.id} thing={s} done={byWhom('Dismissed', s.judged)} text={gistOf(s, lore.persons)} linked={s.id === linked} hint={canAccept && <FactHint suggestions={[s]} />} tag={s.type !== 'new' && <TypeTag s={s} />}>
          {gone && <Typography sx={{ fontSize: 12, color: faint }}>Its entry is gone</Typography>}
          {!gone && <Button size="small" onClick={() => judging.judge([s], 'take_back')} sx={small}><Saving on={judging.savingOf(s.id) === 'take_back'}>Take back</Saving></Button>}
          {canAccept && <Button size="small" onClick={() => judging.judge([s], 'accept')} sx={small}><Saving on={judging.savingOf(s.id) === 'accept'}>Accept</Saving></Button>}
          {!gone && s.choose.length > 0 && <Typography sx={{ fontSize: 12, color: faint }}>Take it back to pick a text</Typography>}
        </Line>
      ),
    }
  }
  const deleted = lore.deletedEntries.map((e) => ({
    at: e.deleted.at,
    row: (
      <Line key={e.id} thing={e} done={byWhom('Entry deleted', e.deleted)} text={e.explanation}>
        <Button size="small" onClick={() => judging.restoreEntry(e)} sx={small}><Saving on={judging.savingOf(e.id) === 'take_back'}>Take back</Saving></Button>
      </Line>
    ),
  }))
  return (
    <Box sx={{ overflowY: { lg: 'auto' }, maxWidth: 900, pb: 6 }}>
      {GROUPS.map(({ state, title, hint }) => {
        const lines = [...dismissed.filter((s) => s.state === state).map(line), ...(state === 'never' ? deleted : [])]
        return (
          <Box key={state} component="section" aria-label={title} sx={{ mb: 3 }}>
            <Typography component="h2" sx={{ fontWeight: 700 }}>{title}</Typography>
            <Typography sx={{ fontSize: 13, color: faint, mb: 1 }}>{hint}</Typography>
            {lines.sort((a, b) => Date.parse(b.at) - Date.parse(a.at)).map((l) => l.row)}
            {!lines.length && <Typography sx={{ fontSize: 13, color: faint, px: 1 }}>None</Typography>}
          </Box>
        )
      })}
    </Box>
  )
}

export default DismissedView
