import React from 'react'
import { useLocation } from 'react-router-dom'
import { Alert, Box, Button, CircularProgress, ToggleButton, ToggleButtonGroup, Typography } from '@mui/material'
import SnackbarAlert from '../alert/SnackbarAlert'
import DismissedView from '../lore/DismissedView'
import LoreView from '../lore/LoreView'
import SuggestionsView from '../lore/SuggestionsView'
import { homeOf } from '../lore/loreModel'
import { useKeys } from '../lore/loreKeys'
import { faint, Key, Saving } from '../lore/LoreParts'
import { isDismissed, isWaiting, landing } from '../lore/suggestionModel'
import { useGroupLore } from '../lore/useGroupLore'
import { useJudging } from '../lore/useJudging'
import { useWaitingCount } from '../lore/useWaitingCount'

// The Group Lore tab: the suggestions that wait, the lore as text, and what was dismissed.
// /settings?tab=lore&entry=<id> opens an entry with its clips, &view=suggestions the inbox, with
// &suggestion=<id> one of them.
const GroupLore = () => {
  const { lore, error, clearError, reload, ...actions } = useGroupLore()
  const judging = useJudging(actions)
  const { search, key: visit } = useLocation()
  const [view, setView] = React.useState(null)
  const [page, setPage] = React.useState(null)
  const [target, setTarget] = React.useState(null)
  const [suggestion, setSuggestion] = React.useState(null) // id of the open one, or the one a link asked for
  const [editing, setEditing] = React.useState({ adding: null, edits: {} })
  const count = useWaitingCount(true)
  const lastError = React.useRef(null) // still there while the message fades out
  if (error) lastError.current = error

  const openEntry = (entry, pageKey = homeOf(entry), clips = false) => {
    setView('lore')
    setPage(pageKey)
    setTarget({ id: entry.id, clips })
  }
  const openPage = (key) => {
    setPage(key)
    setTarget(null)
  }
  const openSuggestion = (id) => {
    setView('suggestions')
    setSuggestion(id)
  }
  // An entry or suggestion {of, id} that a note names, wherever it is by now.
  const openOther = ({ of, id }) => {
    const found = landing(`?${of}=${id}`, lore)
    show(found)
    judging.say(found.message)
  }
  const show = (place) => {
    setView(place.view)
    if (place.entry) openEntry(place.entry, homeOf(place.entry), true)
    if (place.suggestion) setSuggestion(place.suggestion)
  }

  // Once per link, as soon as the lore is there.
  const ready = Boolean(lore)
  React.useEffect(() => {
    if (!ready || (view && !search)) return
    const place = landing(search, lore)
    show(place)
    if (place.message) judging.say(place.message)
  }, [ready, visit]) // eslint-disable-line react-hooks/exhaustive-deps

  // An agent sent something, or somebody else judged.
  const waiting = lore ? lore.suggestions.filter(isWaiting).length : null
  React.useEffect(() => {
    if (waiting !== null && count !== null && count !== waiting) reload()
  }, [count]) // eslint-disable-line react-hooks/exhaustive-deps

  const undo = async () => {
    const results = await judging.undo()
    const back = results?.filter((r) => r.ok && r.suggestion?.state === 'waiting').pop()
    if (back) setSuggestion(back.id)
  }
  useKeys({ u: undo })

  if (!lore && !error) return <CircularProgress size={24} />
  if (!lore)
    return (
      <Alert severity="error" action={<Button color="inherit" size="small" onClick={() => { clearError(); reload() }}>Try again</Button>}>{error}</Alert>
    )

  const dismissed = lore.suggestions.filter(isDismissed).length + lore.deletedEntries.length
  const { message } = judging
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', height: { lg: 'calc(100vh - 100px)' } }}>
      <SnackbarAlert severity="error" open={Boolean(error)} setOpen={clearError}>{lastError.current}</SnackbarAlert>
      <Box sx={{ display: 'flex', columnGap: 2, rowGap: 1, alignItems: 'center', mb: 2, flexWrap: 'wrap' }}>
        <ToggleButtonGroup exclusive size="small" value={view} aria-label="View" onChange={(_, v) => { if (v) { setView(v); setTarget(null) } }}>
          {[['suggestions', 'Suggestions', waiting], ['lore', 'Lore', lore.entries.length], ['dismissed', 'Dismissed', dismissed]].map(([key, label, n]) => (
            <ToggleButton key={key} value={key} sx={{ px: { xs: 1.25, sm: 2 } }}>{label} {n}</ToggleButton>
          ))}
        </ToggleButtonGroup>
        {judging.lastDone && (
          <Button size="small" onClick={undo} sx={{ ml: 0, maxWidth: 340 }}>
            <Box component="span" sx={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>Undo &quot;{judging.lastDone}&quot;</Box><Key>U</Key>
          </Button>
        )}
        <Box data-testid="saving" data-on={judging.isSaving} sx={{ width: 16, color: faint }}><Saving on={judging.isSaving} /></Box>
        <Typography sx={{ fontSize: 12, color: faint, ml: { sm: 'auto' } }}>Every reader gets {lore.noteLength.toLocaleString('en-US')} characters of lore</Typography>
      </Box>
      {message && (
        <Alert
          severity="info" onClose={message.waitingId ? undefined : () => judging.say(null)} sx={{ mb: 2 }}
          action={message.waitingId && <Button color="inherit" size="small" onClick={() => { openSuggestion(message.waitingId); judging.say(null) }}>Open it</Button>}
        >
          {message.text}
        </Alert>
      )}
      {view === 'suggestions' && (
        <SuggestionsView
          lore={lore} judging={judging} openId={suggestion} setOpenId={setSuggestion}
          onOpen={(entry, key) => openEntry(entry, key, true)} onOther={openOther}
        />
      )}
      {view === 'lore' && (
        <LoreView
          lore={lore} actions={{ ...actions, remove: judging.removeEntry }} judging={judging} page={page} target={target} openPage={openPage} openEntry={openEntry}
          editing={editing} setEditing={setEditing} onReview={openSuggestion} onOther={openOther}
        />
      )}
      {view === 'dismissed' && <DismissedView lore={lore} judging={judging} linked={suggestion} />}
    </Box>
  )
}

export default GroupLore
