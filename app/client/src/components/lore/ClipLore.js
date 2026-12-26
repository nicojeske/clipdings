import React from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { Box, Button, Chip, IconButton, Popover, Tooltip, Typography } from '@mui/material'
import CloseIcon from '@mui/icons-material/Close'
import { GroupLoreService } from '../../services'
import { seekPlayer, seekTarget } from '../enrichment/clipSeek'
import { citationLabel, entryPath, KINDS } from './loreModel'
import { ConfirmRemoveClip, danger, faint, KindTag, muted } from './LoreParts'

const Details = ({ entry, clip, trim, onSeek, onRemove }) => {
  const [asking, setAsking] = React.useState(false)
  return (
    <Box sx={{ p: 2, width: 420, maxWidth: '90vw' }} data-testid="clip-lore-details">
      <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
        <KindTag kind={entry.kind} />
        <Typography sx={{ fontSize: 14, fontWeight: 600, flex: 1, minWidth: 0, overflowWrap: 'anywhere' }}>{entry.name}</Typography>
        <Button size="small" component={RouterLink} to={entryPath(entry.id)} sx={{ ml: 0, whiteSpace: 'nowrap' }}>Open entry</Button>
        {entry.kind === 'gag' && (
          <Tooltip title="Doesn't show this gag: remove this clip from it">
            <IconButton size="small" aria-label="Remove this clip" onClick={() => setAsking(true)} sx={{ color: faint }}><CloseIcon sx={{ fontSize: 16 }} /></IconButton>
          </Tooltip>
        )}
      </Box>
      {entry.explanation && <Typography sx={{ fontSize: 13, color: muted, my: 0.5, whiteSpace: 'pre-line', overflowWrap: 'anywhere' }}>{entry.explanation}</Typography>}
      {clip.citations.map((c, i) => (
        <Box key={i} sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <Button size="small" disabled={seekTarget(c.time, trim) === null} onClick={() => onSeek(c.time)} sx={{ ml: 0, minWidth: 48 }}>{citationLabel(c)}</Button>
          <Typography sx={{ fontSize: 13, flex: 1, minWidth: 0, overflowWrap: 'anywhere' }}>„{c.quote}“</Typography>
        </Box>
      ))}
      {asking && <Box sx={{ mt: 1 }}><ConfirmRemoveClip onYes={onRemove} onNo={() => setAsking(false)} /></Box>}
    </Box>
  )
}

// A chip for every Lore Entry the clip shows, on the clip's own page. For admins only.
const ClipLore = ({ videoId, playerRef, trim }) => {
  const [entries, setEntries] = React.useState([])
  const [open, setOpen] = React.useState(null) // {id, anchor}
  const [error, setError] = React.useState(null)

  React.useEffect(() => {
    let live = true
    setEntries([])
    setOpen(null)
    GroupLoreService.ofClip(videoId)
      .then(({ data }) => live && setEntries(data.entries))
      .catch(() => {}) // the page works without the chips
    return () => {
      live = false
    }
  }, [videoId])

  if (!entries.length) return null
  const entry = entries.find((e) => e.id === open?.id)
  const close = () => {
    setOpen(null)
    setError(null)
  }
  const remove = async () => {
    try {
      await GroupLoreService.removeClip(entry.id, videoId)
      setEntries((all) => all.filter((e) => e.id !== entry.id))
      close()
    } catch (err) {
      setError(err.response?.data?.error || 'Could not remove the clip.')
    }
  }
  return (
    <Box data-testid="clip-lore" sx={{ display: 'flex', gap: 0.75, flexWrap: 'wrap', alignItems: 'center' }}>
      <Typography sx={{ fontSize: 13, color: faint }}>Lore</Typography>
      {entries.map((e) => (
        <Chip key={e.id} size="small" label={e.name} onClick={(ev) => setOpen({ id: e.id, anchor: ev.currentTarget })} sx={{ bgcolor: `${KINDS[e.kind].color}26`, color: 'white' }} />
      ))}
      <Popover
        open={Boolean(entry)} anchorEl={open?.anchor} onClose={close}
        anchorOrigin={{ vertical: 'top', horizontal: 'left' }} transformOrigin={{ vertical: 'bottom', horizontal: 'left' }}
      >
        {entry && (
          <Details
            key={entry.id} entry={entry} clip={entry.clips.find((c) => c.video_id === videoId)} trim={trim}
            onSeek={(t) => seekPlayer(playerRef, trim, t)} onRemove={remove}
          />
        )}
        {error && <Typography role="alert" sx={{ fontSize: 13, color: danger, px: 2, pb: 2 }}>{error}</Typography>}
      </Popover>
    </Box>
  )
}

export default ClipLore
