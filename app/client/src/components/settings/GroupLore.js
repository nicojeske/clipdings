import React from 'react'
import { Box, CircularProgress, Typography } from '@mui/material'
import { GroupLoreService } from '../../services'
import { rowBoxSx } from '../../common/modalStyles'

// Read-only: shows what readers get. The page that edits the Lore Entries replaces it.
const GroupLore = () => {
  const [lore, setLore] = React.useState(null)
  const [failed, setFailed] = React.useState(false)

  React.useEffect(() => {
    GroupLoreService.get()
      .then(({ data }) => setLore(data))
      .catch(() => setFailed(true))
  }, [])

  if (!lore && !failed) return <CircularProgress size={24} />

  return (
    <Box>
      <Typography variant="h6" sx={{ mb: 0.5 }}>
        Group Lore
      </Typography>
      <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 2 }}>
        In-jokes, nicknames and running gags. Visible to admins and the drafting agent only. Changing it does not re-run
        Enrichment.
      </Typography>
      <Box sx={{ ...rowBoxSx, display: 'block', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
        <Typography variant="body2">
          {failed ? 'Failed to load Group Lore.' : lore.note || 'There are no Lore Entries yet.'}
        </Typography>
      </Box>
    </Box>
  )
}

export default GroupLore
