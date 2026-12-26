// PROTOTYPE (fireshare-highlights #180), throwaway, never merged.
// Three variants of Fireshare's Group Lore tab on the existing /settings route, switched with
// ?variant=A|B|C, in two situations (?scenario=first|later). Run: npm start, then
// http://localhost:3180/settings?tab=lore
import React from 'react'
import { Box, CircularProgress } from '@mui/material'
import { useLocation } from 'react-router-dom'
import VariantA from './VariantA'
import VariantB from './VariantB'
import VariantC from './VariantC'
import PrototypeBar from './PrototypeBar'
import { param, useLore, waiting } from './store'

export const LoreCount = ({ nav, dot }) => {
  const st = useLore()
  useLocation()
  const n = waiting(st).length
  if (!n || (nav && param('count', 'tab') !== 'nav')) return null
  const at = dot ? { position: 'absolute', ml: 1.5, mt: -0.5 } : { ml: 0.5 }
  return <Box component="span" sx={{ ...at, display: 'inline-block', minWidth: 20, textAlign: 'center', fontSize: 11, fontWeight: 700, lineHeight: '18px', px: 0.5, borderRadius: 99, bgcolor: '#3399FF', color: '#041223' }}>{n}</Box>
}

export default function GroupLorePrototype() {
  const st = useLore()
  useLocation()
  const V = { A: VariantA, B: VariantB, C: VariantC }[param('variant', 'A')]
  return (
    <>
      {st.ready ? <V key={st.scenario} /> : <CircularProgress size={24} />}
      <PrototypeBar />
    </>
  )
}
