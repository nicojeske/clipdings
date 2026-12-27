import { mmss, personName } from '../enrichment/clipContextFormat'
import { seekTarget } from '../enrichment/clipSeek'

// The Lore Entries as the pages show and edit them. No React and no server in here.

// The kinds in the order readers get them. `plural` heads a Person's entries of the kind.
export const KINDS = {
  person: { label: 'Person', plural: 'Names', color: '#4FC3F7' },
  fact: { label: 'Fact', plural: 'Facts', color: '#FFB74D' },
  gag: { label: 'Gag', plural: 'Gags', color: '#F06292' },
  word: { label: 'Word', plural: 'Words', color: '#81C784' },
}

// ---- pages: one per Person ----

// The page of the entries without a Person. The other pages have the Person's id as their key.
export const WHOLE_GROUP = 'all'

export const isAbout = (key) => (x) => (key === WHOLE_GROUP ? !x.persons.length : x.persons.some((p) => p.id === key))

// [{key, title, entries, waiting}]: every Person's page in the order of `persons`, then the whole
// group's. `suggestions` (suggestionModel.js) are those that wait: one stands where it would land,
// a change or removal where its entry is.
export const lorePages = (entries, persons, suggestions = []) =>
  [...persons.map((p) => ({ key: p.id, title: p.name })), { key: WHOLE_GROUP, title: 'The whole group' }].map((page) => ({
    ...page,
    entries: entries.filter(isAbout(page.key)),
    waiting: suggestions.filter((s) => isAbout(page.key)(s.current || s)),
  }))

export const startPage = (pages) => pages.find((p) => p.entries.length || p.waiting.length) || pages[0]

// The page a link to the entry opens.
export const homeOf = (entry) => (entry.persons.length ? entry.persons[0].id : WHOLE_GROUP)

// [{kind, title, color, entries, waiting}] in the order of the kinds, without the empty ones.
// `waiting` has only the new ones: a change or removal belongs to its entry.
export const sections = (entries, suggestions = []) => {
  const news = suggestions.filter((s) => !s.current)
  return Object.entries(KINDS)
    .map(([kind, { plural, color }]) => {
      const ofKind = (x) => x.kind === kind
      return { kind, title: plural, color, entries: entries.filter(ofKind), waiting: news.filter(ofKind) }
    })
    .filter((s) => s.entries.length || s.waiting.length)
}

// ---- search ----

const searchText = (x) =>
  [x.name, x.explanation, ...x.spellings, ...x.misheard, ...x.persons.map((p) => p.name)].join('\n').toLocaleLowerCase()

// The pages with only the entries and suggestions that contain every word of `query`, without those
// that have none, unless the page's own name matches. Null when there is nothing to search for.
export const searchPages = (pages, query) => {
  const words = query.toLocaleLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return null
  const hit = (text) => words.every((w) => text.includes(w))
  const found = (x) => hit(searchText(x))
  return pages
    .map((p) => {
      const waiting = p.waiting.filter(found)
      return { ...p, entries: p.entries.filter((e) => found(e) || waiting.some((s) => s.current?.id === e.id)), waiting }
    })
    .filter((p) => p.entries.length || p.waiting.length || hit(p.title.toLocaleLowerCase()))
}

// ---- editing ----

// A draft has an entry's parts, with the Persons as {id, name}.
export const draftOf = ({ kind, name, explanation, spellings, misheard, persons }) => ({ kind, name, explanation, spellings, misheard, persons })
export const emptyDraft = (person) => ({ kind: 'gag', name: '', explanation: '', spellings: [], misheard: [], persons: person ? [person] : [] })

// The parts of an entry or a draft as the server takes them.
export const partsOf = ({ kind, name, explanation, spellings, misheard, persons }) => ({
  kind, name, explanation, spellings, misheard, person_ids: persons.map((p) => p.id).sort((a, b) => a - b),
})

const differing = (now, before) => Object.fromEntries(Object.entries(now).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(before[k])))

// Only the parts the draft changes: another admin may have changed the others meanwhile.
export const changedParts = (entry, draft) => differing(partsOf(draft), partsOf(entry))

// The same as a draft has them.
const changedDraft = (entry, draft) => {
  const parts = changedParts(entry, draft)
  return Object.fromEntries(Object.entries(draft).filter(([k]) => (k === 'persons' ? 'person_ids' : k) in parts))
}

// ---- an entry that somebody else edits too ----

// An edit: {base, draft, newer}
//   base   the entry the draft was written on; its version is the one that is saved on
//   draft  the form
//   newer  once a newer entry took the place of the one that was open, the parts whose new text
//          the draft hides, else null
export const newEdit = (entry) => ({ base: entry, draft: draftOf(entry), newer: null })

// The edit on the entry as it is now: what the admin wrote stays, the other parts follow.
export const editOn = (entry, edit) => {
  if (edit.base.version === entry.version) return edit
  const [now, own] = [draftOf(entry), Object.keys(changedDraft(edit.base, edit.draft))]
  const draft = { ...now, ...Object.fromEntries(own.map((part) => [part, edit.draft[part]])) }
  const [theirs, hidden] = [changedDraft(edit.base, now), Object.keys(changedDraft(entry, draft))]
  return { base: entry, draft, newer: hidden.filter((part) => part in theirs || edit.newer?.includes(part)) }
}

// Why a draft can't be saved, or null. The server checks the rest and says so itself.
export const problem = (draft) => {
  if (!draft.name.trim()) return 'Needs a name.'
  if (draft.explanation.trim()) return null
  if (draft.kind !== 'word') return 'Needs an explanation.'
  return draft.spellings.length ? null : 'Needs an explanation or a spelling.'
}

// ---- what an entry rests on ----

export const day = (iso) => new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })

const count = (n, one) => `${n} ${one}${n === 1 ? '' : 's'}`

// "6 clips, 4 nights": the Gaming nights they are from.
export const evidenceText = ({ clips, words }) => {
  const nights = new Set(clips.map((c) => c.night).filter(Boolean)).size
  if (clips.length) return [count(clips.length, 'clip'), ...(nights ? [count(nights, 'night')] : [])].join(', ')
  return words.length ? 'No clip, a human wrote it' : 'No clips'
}

export const newClipIds = (entry) => entry.clips.filter((c) => c.new).map((c) => c.video_id)

const ORIGINS = { brief: 'brief', review_note: 'review note', caption: 'caption' }
export const wordsOrigin = ({ origin, compilation, written_at }) =>
  `Written by a human in a ${ORIGINS[origin] || origin}${compilation ? ` for ${compilation}` : ''}${written_at ? `, ${day(written_at)}` : ''}`

export const lastChangeText = ({ last_change: { at, by } }) => `Last changed by ${personName(by) || 'a deleted account'}, ${day(at)}.`
export const originText = (entry) => `${entry.began === 'hand' ? 'Written by hand.' : 'Began as a suggestion.'} ${lastChangeText(entry)}`

// ---- times: a citation has the seconds of the whole clip, also when it was trimmed ----

const LEAD = 1.5 // seconds heard before a quote

export const citationLabel = ({ time, source }) => (time == null ? source : mmss(time))

// Where the player starts for a citation, in the time of the file it plays: the start of the clip
// for one without a time, null when the quote was trimmed off.
export const playFrom = ({ time }, trim) => {
  if (time == null) return 0
  const at = seekTarget(time, trim)
  return at === null ? null : Math.max(0, at - LEAD)
}

// What to play for a human's words: the clip they are about, or null.
export const cueOfWords = ({ text, clip }) => clip && { clip, citation: { time: null, quote: text, source: null } }

export const watchPath = (videoId, citation, trim) => {
  const from = playFrom(citation, trim)
  return `/watch/${videoId}${from ? `?t=${from}` : ''}`
}

// ---- links ----

export const entryPath = (id) => `/settings?tab=lore&entry=${id}`
