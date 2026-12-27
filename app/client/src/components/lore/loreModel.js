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

// [{key, title, entries}]: every Person's page in the order of `persons`, then the whole group's.
export const lorePages = (entries, persons) =>
  [...persons.map((p) => ({ key: p.id, title: p.name })), { key: WHOLE_GROUP, title: 'The whole group' }].map((page) => ({
    ...page,
    entries: entries.filter(isAbout(page.key)),
  }))

export const startPage = (pages) => pages.find((p) => p.entries.length) || pages[0]

// The page a link to the entry opens.
export const homeOf = (entry) => (entry.persons.length ? entry.persons[0].id : WHOLE_GROUP)

// [{kind, title, color, entries}] in the order of the kinds, without the empty ones.
export const sections = (entries) =>
  Object.entries(KINDS)
    .map(([kind, { plural, color }]) => ({ kind, title: plural, color, entries: entries.filter((e) => e.kind === kind) }))
    .filter((s) => s.entries.length)

// ---- search ----

const searchText = (x) =>
  [x.name, x.explanation, ...x.spellings, ...x.misheard, ...x.persons.map((p) => p.name)].join('\n').toLocaleLowerCase()

// The pages with only the entries that contain every word of `query`, without those that have
// none, unless the page's own name matches. Null when there is nothing to search for.
export const searchPages = (pages, query) => {
  const words = query.toLocaleLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return null
  const hit = (text) => words.every((w) => text.includes(w))
  return pages
    .map((p) => ({ ...p, entries: p.entries.filter((e) => hit(searchText(e))) }))
    .filter((p) => p.entries.length || hit(p.title.toLocaleLowerCase()))
}

// ---- editing ----

// A draft has an entry's parts, with the Persons as {id, name}.
export const draftOf = ({ kind, name, explanation, spellings, misheard, persons }) => ({ kind, name, explanation, spellings, misheard, persons })
export const emptyDraft = (person) => ({ kind: 'gag', name: '', explanation: '', spellings: [], misheard: [], persons: person ? [person] : [] })

// The parts of an entry or a draft as the server takes them.
export const partsOf = ({ kind, name, explanation, spellings, misheard, persons }) => ({
  kind, name, explanation, spellings, misheard, person_ids: persons.map((p) => p.id).sort((a, b) => a - b),
})

// Only the parts the draft changes: another admin may have changed the others meanwhile.
export const changedParts = (entry, draft) => {
  const before = partsOf(entry)
  return Object.fromEntries(Object.entries(partsOf(draft)).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(before[k])))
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

export const evidenceText = ({ clips, words }) => {
  if (clips.length) return `${clips.length} ${clips.length === 1 ? 'clip' : 'clips'}`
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

export const watchPath = (videoId, citation, trim) => {
  const from = playFrom(citation, trim)
  return `/watch/${videoId}${from ? `?t=${from}` : ''}`
}

// ---- links ----

export const entryPath = (id) => `/settings?tab=lore&entry=${id}`
