// PROTOTYPE (fireshare-highlights #180), throwaway. Entries and suggestions in memory only: a
// reload starts again. Nothing here talks to a server but the read of the local trial data.
import React from 'react'

let state = { ready: false, scenario: null, clips: {}, persons: [], entries: [], suggestions: [], history: [], recent: [] }
let raw = null
const subs = new Set()
const set = (next) => {
  state = { ...state, ...next }
  subs.forEach((fn) => fn())
}
const snap = (label) => ({ history: [...state.history, { label, entries: state.entries, suggestions: state.suggestions, recent: state.recent }] })
const clone = (x) => JSON.parse(JSON.stringify(x))
const now = () => new Date().toISOString().slice(0, 16)
const ME = 'admin'

export const param = (key, fallback) => new URLSearchParams(window.location.search).get(key) || sessionStorage.getItem(`lore-${key}`) || fallback

let loading = null
export const loadScenario = (scenario) => {
  loading = loading || fetch('/api/proto/lore').then((r) => r.json())
  return loading.then((data) => {
    raw = data
    if (state.scenario === scenario) return
    set({ ready: true, scenario, clips: data.clips, persons: data.persons, ...clone(data[scenario]), history: [], recent: [] })
  })
}

export const useLore = () => {
  const s = React.useSyncExternalStore((fn) => (subs.add(fn), () => subs.delete(fn)), () => state)
  React.useEffect(() => {
    if (!state.ready) loadScenario(param('scenario', 'first'))
  }, [])
  return s
}

const patch = (id, change) => state.suggestions.map((s) => (s.id === id ? { ...s, ...change } : s))
const stamp = { changedBy: ME }

// Returns 'changed' or 'gone' when somebody got in between, else 'ok'.
export const judge = (id, verdict, { body, picks } = {}) => {
  const s = state.suggestions.find((x) => x.id === id)
  if (s.meanwhile === 'judged') {
    set({ suggestions: patch(id, { state: 'accepted', meanwhile: null, judgedBy: 'nico', judged: now() }) })
    return 'gone'
  }
  if (s.meanwhile === 'extended' && verdict === 'accept') {
    const more = { ...s.body.citations?.[0], quote: s.body.citations?.[0]?.quote || '', fresh: true }
    set({
      suggestions: patch(id, {
        meanwhile: null,
        body: { ...s.body, explanation: s.body.explanation && `${s.body.explanation} (vom Agenten ergänzt)`, citations: [...(s.body.citations || []), more] },
      }),
    })
    return 'changed'
  }
  const h = snap(`${verdict === 'accept' ? 'Accepted' : verdict === 'never' ? 'Never' : 'Not yet'}: ${nameOf(s)}`)
  let entries = state.entries
  if (verdict === 'accept') {
    if (s.type === 'new') entries = [...entries, { ...clone(body || s.body), words: s.words, id: s.id.replace(/^s-/, 'e-'), origin: 'suggestion', ...stamp, changedAt: now() }]
    if (s.type === 'remove') entries = entries.filter((e) => e.id !== s.entry)
    if (s.type === 'change')
      entries = entries.map((e) => {
        if (e.id !== s.entry) return e
        const parts = Object.fromEntries(Object.entries(s.changes).filter(([k]) => picks?.[k] !== 'mine').map(([k, c]) => [k, c.new]))
        return { ...e, ...parts, ...(body || {}), ...stamp, changedAt: now() }
      })
  }
  set({
    ...h,
    entries,
    recent: [{ id, name: nameOf(s), verdict, edited: Boolean(body) }, ...state.recent],
    suggestions: patch(id, { state: { accept: 'accepted', never: 'never', notyet: 'notyet' }[verdict], judged: now(), judgedBy: ME }),
  })
  return 'ok'
}

export const undo = () => {
  const last = state.history[state.history.length - 1]
  if (last) set({ entries: last.entries, suggestions: last.suggestions, recent: last.recent, history: state.history.slice(0, -1) })
}
export const takeBack = (id) => set({ ...snap('Taken back'), suggestions: patch(id, { state: 'waiting', deletedEntry: false }) })
export const meanwhile = (id, what) => set({ suggestions: patch(id, { meanwhile: what }) })
export const saveEntry = (entry) => {
  const e = { ...entry, id: entry.id || `e-${Date.now()}`, origin: entry.origin || 'hand', ...stamp, changedAt: now() }
  const known = state.entries.some((x) => x.id === e.id)
  set({ ...snap(`Saved: ${e.name}`), entries: known ? state.entries.map((x) => (x.id === e.id ? e : x)) : [...state.entries, e] })
  return e.id
}
export const deleteEntry = (e) =>
  set({
    ...snap(`Deleted: ${e.name}`),
    entries: state.entries.filter((x) => x.id !== e.id),
    suggestions: [
      ...state.suggestions.filter((s) => !(s.entry === e.id && s.state === 'waiting')),
      { id: `s-del-${e.id}`, type: 'new', state: 'never', deletedEntry: true, body: clone(e), reason: '', judged: now(), judgedBy: ME },
    ],
  })
export const removeCitation = (entryId, c) =>
  set({ ...snap('Clip removed'), entries: state.entries.map((e) => (e.id === entryId ? { ...e, citations: e.citations.filter((x) => x !== c) } : e)) })
export const markSeen = (entryId) =>
  set({ entries: state.entries.map((e) => (e.id === entryId ? { ...e, citations: e.citations.map((c) => ({ ...c, fresh: false })) } : e)) })

// ---- reading ----
export const entryOf = (s) => state.entries.find((e) => e.id === s.entry)
export const nameOf = (s) => s.body?.name || entryOf(s)?.name || s.entry
export const subject = (s) => (s.type === 'new' ? s.body : entryOf(s) || s.body)
export const waiting = (st) => st.suggestions.filter((s) => s.state === 'waiting')
export const dismissed = (st) => st.suggestions.filter((s) => s.state === 'never' || s.state === 'notyet')
export const nights = (st, citations = []) => new Set(citations.map((c) => st.clips[c.clip]?.night)).size
export const clipCount = (citations = []) => new Set(citations.map((c) => c.clip)).size
export const freshCount = (e) => e.citations.filter((c) => c.fresh).length
export const noteLength = (st) =>
  st.entries.reduce((n, e) => n + e.name.length + (e.explanation || '').length + e.spellings.join(', ').length + e.misheard.join(', ').length + 12, 0)
export const problem = (b) => {
  if (!b.name?.trim()) return 'Needs a name.'
  if (b.kind === 'word' ? !b.explanation?.trim() && !b.spellings.length : !b.explanation?.trim())
    return b.kind === 'word' ? 'Needs an explanation or a spelling.' : 'Needs an explanation.'
  return null
}
export const fmt = (t) => (t == null ? 'title' : `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`)
export const day = (iso) => new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
