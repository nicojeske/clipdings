// PROTOTYPE. The entries a clip shows, on the clip's own page, for admins. Three places, one per
// variant: a row of chips under the title (A), a card of its own (B), a tab in Clip Context (C).
import React from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { Box, Button, Chip, IconButton, Popover, Tooltip, Typography } from '@mui/material'
import CloseIcon from '@mui/icons-material/Close'
import { seekPlayer } from '../enrichment/clipSeek'
import { fmt, param, removeCitation, useLore } from './store'
import { faint, KINDS, KindTag, muted } from './parts'

const useClipEntries = (videoId) => {
  const st = useLore()
  return st.entries.map((e) => ({ e, cites: e.citations.filter((c) => c.clip === videoId) })).filter((x) => x.cites.length)
}
export const useClipLoreTab = (videoId) => {
  const n = useClipEntries(videoId).length
  return param('variant', 'D') === 'C' ? n : 0
}

const Item = ({ e, cites, seek }) => (
  <Box sx={{ py: 1 }}>
    <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
      <KindTag kind={e.kind} />
      <Typography sx={{ fontSize: 14, fontWeight: 600, flex: 1 }}>{e.name}</Typography>
      <Button size="small" component={RouterLink} to={`/settings?tab=lore&entry=${e.id}`} sx={{ ml: 0 }}>Open entry</Button>
    </Box>
    <Typography sx={{ fontSize: 13, color: muted, my: 0.5 }}>{e.explanation}</Typography>
    {cites.map((c, i) => (
      <Box key={i} sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
        <Button size="small" onClick={() => c.t != null && seek(c.t)} disabled={c.t == null} sx={{ ml: 0, minWidth: 48 }}>{fmt(c.t)}</Button>
        <Typography sx={{ fontSize: 13, flex: 1 }}>„{c.quote}“</Typography>
        <Tooltip title="Doesn't belong here: take this clip off the entry"><IconButton size="small" onClick={() => removeCitation(e.id, c)} sx={{ color: faint }}><CloseIcon sx={{ fontSize: 16 }} /></IconButton></Tooltip>
      </Box>
    ))}
  </Box>
)

export default function ClipLore({ place, videoId, playerRef, trim }) {
  const items = useClipEntries(videoId)
  const [at, setAt] = React.useState(null) // {el, id}
  const seek = (t) => seekPlayer(playerRef, trim, t)
  const wanted = { A: 'row', B: 'card', C: 'tab', D: 'row' }[param('variant', 'D')]
  if (place !== wanted || !items.length) return null
  if (place === 'row') {
    const open = items.find((x) => x.e.id === at?.id)
    return (
      <Box sx={{ display: 'flex', gap: 0.75, flexWrap: 'wrap', alignItems: 'center' }}>
        <Typography sx={{ fontSize: 13, color: faint }}>Lore</Typography>
        {items.map(({ e }) => (
          <Chip key={e.id} size="small" label={e.name} onClick={(ev) => setAt({ el: ev.currentTarget, id: e.id })} sx={{ bgcolor: `${KINDS[e.kind].color}26`, color: 'white' }} />
        ))}
        <Popover open={Boolean(open)} anchorEl={at?.el} onClose={() => setAt(null)} anchorOrigin={{ vertical: 'top', horizontal: 'left' }} transformOrigin={{ vertical: 'bottom', horizontal: 'left' }}>
          <Box sx={{ p: 2, width: 420, maxWidth: '90vw' }}>{open && <Item {...open} seek={seek} />}</Box>
        </Popover>
      </Box>
    )
  }
  const list = items.map((x) => <Item key={x.e.id} {...x} seek={seek} />)
  if (place === 'tab') return <Box>{list}</Box>
  return (
    <Box sx={{ border: '1px solid #FFFFFF14', borderRadius: 2, bgcolor: '#0B132B66', px: 1.5, py: 1 }}>
      <Typography sx={{ fontSize: 14, fontWeight: 600 }}>Group Lore</Typography>
      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', md: '1fr 1fr' }, columnGap: 4 }}>{list}</Box>
    </Box>
  )
}
