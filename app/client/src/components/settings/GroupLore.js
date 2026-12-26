import React from 'react'
import { useLocation } from 'react-router-dom'
import { Alert, Box, Button, CircularProgress, Typography } from '@mui/material'
import SnackbarAlert from '../alert/SnackbarAlert'
import LoreView from '../lore/LoreView'
import { homeOf } from '../lore/loreModel'
import { faint } from '../lore/LoreParts'
import { useGroupLore } from '../lore/useGroupLore'

// The Group Lore tab. /settings?tab=lore&entry=<id> opens one entry with its clips.
const GroupLore = () => {
  const { lore, error, clearError, reload, ...actions } = useGroupLore()
  const { search, key: visit } = useLocation()
  const linked = new URLSearchParams(search).get('entry')
  const [page, setPage] = React.useState(null)
  const [target, setTarget] = React.useState(null)
  const [missing, setMissing] = React.useState(false)
  const lastError = React.useRef(null) // still there while the message fades out
  if (error) lastError.current = error

  const openEntry = (entry, pageKey = homeOf(entry), clips = false) => {
    setPage(pageKey)
    setTarget({ id: entry.id, clips })
  }
  const openPage = (key) => {
    setPage(key)
    setTarget(null)
  }

  // Once per visit to the link, as soon as the lore is there.
  const ready = Boolean(lore)
  React.useEffect(() => {
    if (!ready || !linked) return
    const entry = lore.entries.find((e) => e.id === linked)
    setMissing(!entry)
    if (entry) openEntry(entry, homeOf(entry), true)
  }, [ready, linked, visit]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!lore && !error) return <CircularProgress size={24} />
  if (!lore)
    return (
      <Alert severity="error" action={<Button color="inherit" size="small" onClick={() => { clearError(); reload() }}>Try again</Button>}>{error}</Alert>
    )

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', height: { lg: 'calc(100vh - 100px)' } }}>
      <SnackbarAlert severity="error" open={Boolean(error)} setOpen={clearError}>{lastError.current}</SnackbarAlert>
      <Typography sx={{ fontSize: 12, color: faint, mb: 1.5 }}>Every reader gets {lore.noteLength.toLocaleString('en-US')} characters of lore</Typography>
      {missing && <Alert severity="info" onClose={() => setMissing(false)} sx={{ mb: 2 }}>The linked entry doesn&apos;t exist any more.</Alert>}
      <LoreView lore={lore} actions={actions} page={page} target={target} openPage={openPage} openEntry={openEntry} />
    </Box>
  )
}

export default GroupLore
