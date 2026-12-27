import { personName } from '../enrichment/clipContextFormat'
import { day, draftOf, evidenceText, homeOf, KINDS, lorePages } from './loreModel'

// The Lore Suggestions as the pages show them. No React and no server in here.
// The shape of a suggestion as the server gives it: docs/ApiTokens.md, "Lore Suggestions".

export const TYPES = {
  new: { label: 'New', color: '#3EE07F' },
  change: { label: 'Change', color: '#FFDC48' },
  removal: { label: 'Remove', color: '#FF7A86' },
}
const RETURNED = { label: 'Came back', color: '#CE93D8' }
export const typeOf = (s) => (s.came_back ? RETURNED : TYPES[s.type])

// ---- reading one ----

const NOTHING = { kind: 'gag', name: '', explanation: '', spellings: [], misheard: [], persons: [] }

// A suggestion with the parts of the entry it is about beside its own fields: kind, name,
// explanation, spellings, misheard, persons [{id, name}], as they would be once it is accepted.
// So it can stand wherever an entry can. `current` is the entry it changes or removes, null for a
// new one. All other functions here take suggestions that were read like this.
export const readSuggestion = (s, entries, persons) => {
  const current = (s.type !== 'new' && entries.find((e) => e.id === s.entry?.id)) || null
  const { person_ids: ids, ...parts } = s.parts
  const before = current ? draftOf(current) : { ...NOTHING, ...(s.entry && { kind: s.entry.kind, name: s.entry.name }) }
  return { ...s, current, ...before, ...parts, persons: ids ? persons.filter((p) => ids.includes(p.id)) : before.persons }
}

export const isWaiting = (s) => s.state === 'waiting'
export const isDismissed = (s) => s.state === 'not_yet' || s.state === 'never'

// ---- the parts of a change ----

export const PART_LABELS = {
  kind: 'Kind', name: 'Name', explanation: 'Explanation', spellings: 'Spellings', misheard: 'Misheard as', person_ids: 'About',
}

export const partText = (part, value, persons) => {
  if (part === 'kind') return KINDS[value].label
  const list = part === 'person_ids' ? persons.filter((p) => value.includes(p.id)).map((p) => p.name) : value
  return (Array.isArray(list) ? list.join(', ') : list) || 'None'
}

const plain = (value) => JSON.stringify(Array.isArray(value) ? [...value].sort() : value)

// The parts a change still changes. One that was edited since the agent read it, and has no second
// text to choose, is one the entry says already.
export const openParts = (s) =>
  Object.keys(s.parts).filter((p) => s.choose.includes(p) || !(p in s.now) || plain(s.now[p]) === plain(s.old[p]))

// ---- the inbox ----

// [{key, title, suggestions}]: under the first Person each is about, in the order of the pages.
export const inboxGroups = (suggestions, persons, kind = null) =>
  lorePages([], persons)
    .map(({ key, title }) => ({ key, title, suggestions: suggestions.filter((s) => homeOf(s) === key && (!kind || s.kind === kind)) }))
    .filter((g) => g.suggestions.length)

// [[kind, how many]] of the kinds there are.
export const kindCounts = (suggestions) =>
  Object.keys(KINDS)
    .map((kind) => [kind, suggestions.filter((s) => s.kind === kind).length])
    .filter(([, n]) => n)

// What to open once `id` is gone from a list that was in the order of `order`: the next that is
// `left`, at the end the one before, null when there is none.
export const neighbour = (order, id, left) => {
  const at = order.indexOf(id)
  const there = (x) => left.includes(x)
  return order.slice(at + 1).find(there) || order.slice(0, Math.max(0, at)).reverse().find(there) || null
}

// ---- in words ----

const FATES = {
  accepted: (name) => `accepted "${name}"`,
  not_yet: (name) => `dismissed "${name}" as "not yet"`,
  never: (name) => `dismissed "${name}" as "never"`,
}
export const fateOf = (s) =>
  isWaiting(s) ? `"${s.name}" waits.` : `${personName(s.judged.by) || 'Somebody'} ${FATES[s.state](s.name)} on ${day(s.judged.at)}.`

export const restsOn = (s) => (s.same_as && !s.clips.length && !s.words.length ? `Same as "${s.same_as.name}"` : evidenceText(s))

export const gistOf = (s, persons) => {
  if (s.type === 'removal') return s.reason
  if (s.type === 'new') return s.explanation || partText('spellings', s.spellings)
  return Object.entries(s.parts).map(([part, value]) => `${PART_LABELS[part]}: ${partText(part, value, persons)}`).join(' ')
}

// Whether accepting these brings a fact into the lore, or leaves one there.
export const bringsFact = (suggestions) => suggestions.some((s) => s.kind === 'fact' && s.type !== 'removal')

// ---- links ----

export const VIEWS = ['suggestions', 'lore', 'dismissed']

export const suggestionPath = (id) => `/settings?tab=lore&view=suggestions&suggestion=${id}`

// What a visit to the page opens: {view, entry?, suggestion?: id, message?}.
export const landing = (search, { entries, suggestions }) => {
  const link = new URLSearchParams(search)
  if (link.get('entry')) {
    const entry = entries.find((e) => e.id === link.get('entry'))
    return entry ? { view: 'lore', entry } : { view: 'lore', message: "The linked entry doesn't exist any more." }
  }
  if (link.get('suggestion')) {
    const s = suggestions.find((x) => x.id === link.get('suggestion'))
    if (!s) return { view: 'suggestions', message: "The linked suggestion isn't there any more." }
    if (isWaiting(s)) return { view: 'suggestions', suggestion: s.id }
    if (isDismissed(s)) return { view: 'dismissed', suggestion: s.id, message: fateOf(s) }
    const entry = entries.find((e) => e.id === s.entry.id)
    return { view: 'lore', ...(entry && { entry }), message: fateOf(s) }
  }
  if (VIEWS.includes(link.get('view'))) return { view: link.get('view') }
  return { view: suggestions.some(isWaiting) ? 'suggestions' : 'lore' }
}
