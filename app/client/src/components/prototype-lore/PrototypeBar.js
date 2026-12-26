// PROTOTYPE. The switcher. Not part of any design.
import React from 'react'
import { Box, Button, IconButton, Typography } from '@mui/material'
import ChevronLeftIcon from '@mui/icons-material/ChevronLeft'
import ChevronRightIcon from '@mui/icons-material/ChevronRight'
import { useNavigate, useLocation } from 'react-router-dom'
import { loadScenario, meanwhile, param, useLore, waiting } from './store'

export const VARIANTS = { A: 'Inbox', B: 'One at a time', C: 'Lore as a document', D: 'Inbox + Person pages' }
let openId = null
export const setOpenId = (id) => (openId = id)

export const useParamState = (key, fallback) => {
  const navigate = useNavigate()
  const location = useLocation()
  const value = param(key, fallback)
  const setValue = (v) => {
    sessionStorage.setItem(`lore-${key}`, v)
    const q = new URLSearchParams(location.search)
    q.set(key, v)
    q.delete('entry')
    navigate(`${location.pathname}?${q}`, { replace: true })
  }
  return [value, setValue]
}

export default function PrototypeBar() {
  const st = useLore()
  const [variant, setVariant] = useParamState('variant', 'D')
  const [scenario, setScenario] = useParamState('scenario', 'first')
  const [count, setCount] = useParamState('count', 'nav')
  const keys = Object.keys(VARIANTS)
  const step = (d) => setVariant(keys[(keys.indexOf(variant) + d + keys.length) % keys.length])
  const ref = React.useRef(step)
  ref.current = step
  React.useEffect(() => { ['variant', 'scenario', 'count'].forEach((k) => sessionStorage.setItem(`lore-${k}`, param(k, { variant: 'D', scenario: 'first', count: 'nav' }[k]))) }, [])
  React.useEffect(() => { loadScenario(scenario) }, [scenario])
  React.useEffect(() => {
    const fn = (e) => {
      if (e.target.closest?.('input,textarea,video,[contenteditable]')) return
      if (e.key === 'ArrowLeft') ref.current(-1)
      if (e.key === 'ArrowRight') ref.current(1)
    }
    window.addEventListener('keydown', fn)
    return () => window.removeEventListener('keydown', fn)
  }, [])
  if (import.meta.env.PROD) return null
  const target = () => (waiting(st).some((s) => s.id === openId) ? openId : waiting(st)[0]?.id)
  const b = { ml: 0, color: '#111', fontSize: 12, py: 0.25, minWidth: 0 }
  return (
    <Box data-testid="proto-bar" sx={{ position: 'fixed', bottom: 12, left: '50%', transform: 'translateX(-50%)', zIndex: 2000, display: 'flex', alignItems: 'center', gap: 0.5, bgcolor: '#FFE55C', color: '#111', borderRadius: 99, px: 1, py: 0.25, boxShadow: '0 4px 20px #000A', whiteSpace: 'nowrap' }}>
      <IconButton size="small" onClick={() => step(-1)} sx={{ color: '#111' }}><ChevronLeftIcon /></IconButton>
      <Typography sx={{ fontSize: 13, fontWeight: 800, minWidth: 150, textAlign: 'center' }}>{variant} ({VARIANTS[variant]})</Typography>
      <IconButton size="small" onClick={() => step(1)} sx={{ color: '#111' }}><ChevronRightIcon /></IconButton>
      <Button size="small" sx={b} onClick={() => setScenario(scenario === 'first' ? 'later' : 'first')}>Situation: {scenario === 'first' ? 'first pass' : 'a day later'}</Button>
      <Button size="small" sx={b} onClick={() => setCount(count === 'tab' ? 'nav' : 'tab')}>Count: {count === 'tab' ? 'tab only' : 'tab + sidebar'}</Button>
      <Button size="small" sx={b} title="Pretend the agent adds to the open suggestion; then accept it" onClick={() => meanwhile(target(), 'extended')}>Agent adds</Button>
      <Button size="small" sx={b} title="Pretend another admin judges the open suggestion first; then judge it" onClick={() => meanwhile(target(), 'judged')}>Other admin first</Button>
    </Box>
  )
}
