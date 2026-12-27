import React from 'react'
import { Badge, Box } from '@mui/material'

const colours = { bgcolor: '#3399FF', color: '#041223', fontWeight: 700 }

// The number of waiting Lore Suggestions behind a tab's or page's name; nothing without any.
export const WaitingCount = ({ n }) =>
  n ? (
    <Box
      component="span" data-testid="waiting-count" title={`${n} Lore ${n === 1 ? 'Suggestion waits' : 'Suggestions wait'}`}
      sx={{ ...colours, display: 'inline-block', fontSize: 11, lineHeight: '18px', minWidth: 18, px: 0.6, borderRadius: '9px', textAlign: 'center', ml: 0.5 }}
    >
      {n > 999 ? '999+' : n}
    </Box>
  ) : null

// The same on an icon, where there is no room for a name.
export const WaitingBadge = ({ n, children }) => (
  <Badge badgeContent={n || 0} max={99} sx={{ '& .MuiBadge-badge': { ...colours, fontSize: 10, height: 16, minWidth: 16, px: 0.5 } }}>{children}</Badge>
)
