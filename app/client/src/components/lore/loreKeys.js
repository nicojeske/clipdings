import React from 'react'
import { isTyping, overlayOpen } from '../enrichment/keyGuards'

// The keys of the Group Lore page.

const HOLD = new Set(['j', 'k']) // may be held down; all others judge or play, once per press
const TICKS = ['checkbox', 'radio'] // inputs that take no text

const typesIn = (el) => isTyping(el) && !TICKS.includes(el.type)

// `keys` {letter: action, digit: action(1..9)}. Nothing happens while text is typed, with a modifier or
// under a dialog or menu.
export const handleKey = (event, keys, doc = document) => {
  if (event.ctrlKey || event.metaKey || event.altKey) return
  if (typesIn(event.target) || typesIn(doc.activeElement) || overlayOpen(event.target, null, doc)) return
  const key = event.key.toLowerCase()
  if (event.repeat && !HOLD.has(key)) return
  const action = /^[1-9]$/.test(key) ? keys.digit && (() => keys.digit(Number(key))) : key.length === 1 && Object.hasOwn(keys, key) && keys[key]
  if (!action) return
  event.preventDefault()
  action()
}

// The keys change together with what the page shows (layout effects): a key pressed right after the
// next suggestion shows would else still go to the one before.
export const useKeys = (keys) => {
  const latest = React.useRef(keys)
  React.useLayoutEffect(() => {
    latest.current = keys
  })
  React.useLayoutEffect(() => {
    const onKey = (event) => handleKey(event, latest.current)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
}
