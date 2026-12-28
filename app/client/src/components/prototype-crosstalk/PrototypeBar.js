// PROTOTYPE, throwaway (#100). Never merge. The bar that is no part of the design: variant, clip, role.
import React from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import { useVariant, VARIANTS } from './variant'

const CLIPS = { busy: 'Everyone at once', 'busy-mix': 'Everyone at once, from the Mix (today)', ordinary: 'Ordinary conversation', bleed: 'Open speakers (friends on the Mic)' }
const ROLES = { viewer: 'viewer: the list', reviewer: 'reviewer: the editor' }

export function PrototypeBar() {
  const variant = useVariant()
  const [q, setQ] = useSearchParams()
  const id = useLocation().pathname.split('/').pop()
  const put = (k, v) => {
    const next = new URLSearchParams(q)
    next.set(k, v)
    return next
  }
  const keys = Object.keys(VARIANTS)
  const go = (d) => setQ(put('variant', keys[(keys.indexOf(variant) + d + keys.length) % keys.length]), { replace: true })
  const button = { background: '#0002', border: '1px solid #0004', borderRadius: 8, color: '#000', padding: '3px 9px', cursor: 'pointer', font: 'inherit' }
  if (!import.meta.env.DEV) return null
  return (
    <div onPointerDown={(e) => e.stopPropagation()} style={{ position: 'fixed', top: 6, left: '50%', transform: 'translateX(-50%)', zIndex: 9999, background: '#FFEB3B', color: '#000', borderRadius: 12, padding: 6, font: '12px/1.4 monospace', boxShadow: '0 4px 20px #000A', display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', justifyContent: 'center', width: 'max-content', maxWidth: 'calc(100vw - 16px)', boxSizing: 'border-box' }}>
      <button type="button" style={button} onClick={() => go(-1)}>←</button>
      <b style={{ minWidth: 210, textAlign: 'center' }}>{variant} ({VARIANTS[variant]})</b>
      <button type="button" style={button} onClick={() => go(1)}>→</button>
      <select style={button} value={id} onChange={(e) => window.location.assign(`/watch/${e.target.value}?${q}`)}>
        {Object.entries(CLIPS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      <select style={button} value={q.get('role') || 'viewer'} onChange={(e) => window.location.assign(`/watch/${id}?${put('role', e.target.value)}`)}>
        {Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      <button type="button" style={button} title="Throw away the edits on this clip" onClick={() => fetch(`/api/clips/${id}/correction`, { method: 'DELETE' }).then(() => window.location.reload())}>start over</button>
    </div>
  )
}
