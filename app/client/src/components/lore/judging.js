import { changedParts, draftOf, partsOf, problem } from './loreModel'
import { fateOf, isWaiting, openParts } from './suggestionModel'

// Judging Lore Suggestions: what an admin did to one before the verdict (its card), what is sent
// to the server, and what came of it. No React and no server in here.
//
// A card: {seen, draft, picks, without, notice}
//   seen     the suggestion the admin has in front of them; its version is the one judged
//   draft    the form of "Accept with edits" (loreModel.js), null while it is closed
//   picks    {part: 'now' | 'suggested'} of a change whose entry was edited meanwhile
//   without  ids of the clips struck out in the form
//   notice   {text, parts} once a newer version took the place of the one that was open; `parts`
//            are those whose new text the admin's own edits hide

const draftKey = (part) => (part === 'person_ids' ? 'persons' : part)
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)

export const newCard = (s) => ({ seen: s, draft: null, picks: {}, without: [], notice: null })

// The entry as it would be after accepting.
export const suggestedDraft = (s, picks) => {
  const all = draftOf(s)
  if (!s.current) return all
  const parts = openParts(s).filter((p) => picks[p] !== 'now').map(draftKey)
  return { ...draftOf(s.current), ...Object.fromEntries(parts.map((p) => [p, all[p]])) }
}

export const toggleEdit = (s, card) =>
  card.draft ? { ...card, draft: null, without: [] } : { ...card, draft: suggestedDraft(s, card.picks) }

export const pickText = (s, card, part, which) => {
  const picks = { ...card.picks, [part]: which }
  const key = draftKey(part)
  return { ...card, picks, draft: card.draft && { ...card.draft, [key]: suggestedDraft(s, picks)[key] } }
}

export const strikeClip = (card, videoId) => ({
  ...card, without: card.without.includes(videoId) ? card.without.filter((v) => v !== videoId) : [...card.without, videoId],
})

const editedKeys = (s, card) => {
  const before = suggestedDraft(s, card.picks)
  return Object.keys(before).filter((k) => !same(before[k], card.draft[k]))
}

// Why a suggestion can't be accepted yet, or null.
export const blockedBy = (s, card) => {
  const wrong = card.draft && problem(card.draft)
  if (wrong) return wrong
  const own = card.draft ? editedKeys(s, card) : []
  return s.choose.some((p) => !card.picks[p] && !own.includes(draftKey(p))) ? 'Pick one of the two texts first.' : null
}

export const acceptLabel = (s, card) => {
  if (s.type === 'removal') return 'Remove the entry'
  if (card.draft) return 'Accept with edits'
  return s.type === 'change' ? 'Accept change' : 'Accept'
}

// ---- a newer version ----

const theAgents = (s) => [s.parts, s.reason, s.differs_from, s.clips, s.words]

// The card for a suggestion as it is now. When it changed since the admin saw it, what they did
// is carried over and the notice says what happened. `own`: they made its entry what it is now
// themselves, which is only worth a notice where it hides their edits of the suggestion.
export const cardFor = (s, card, own = false) => {
  if (!card) return newCard(s)
  const { seen } = card
  if (seen.version === s.version) return card
  const picks = Object.fromEntries(
    Object.entries(card.picks).filter(([p]) => s.choose.includes(p) && same(seen.now[p], s.now[p]) && same(seen.parts[p], s.parts[p])),
  )
  const mine = card.draft ? editedKeys(seen, card) : []
  const before = suggestedDraft(seen, {})
  const after = suggestedDraft(s, {})
  const byAgent = !same(theAgents(seen), theAgents(s))
  const parts = mine.filter((k) => !same(before[k], after[k]))
  return {
    seen: s,
    picks,
    draft: card.draft && { ...suggestedDraft(s, picks), ...Object.fromEntries(mine.map((k) => [k, card.draft[k]])) },
    without: card.without.filter((v) => s.clips.some((c) => c.video_id === v)),
    notice: own && !byAgent && !parts.length ? null : {
      text: byAgent
        ? 'The agent added to this suggestion while you had it open. This is the new version.'
        : 'Its entry was edited while you had this open. This is how it looks now.',
      parts,
    },
  }
}

// ---- what is sent ----

const editedParts = (s, draft) => {
  if (!s.current) return Object.fromEntries(Object.entries(partsOf(draft)).filter(([p, v]) => !same(v, s.parts[p])))
  const all = partsOf(draft)
  return { ...changedParts(s.current, draft), ...Object.fromEntries(openParts(s).map((p) => [p, all[p]])) }
}

// The server refuses a Person who was deleted since the agent named them.
const withoutGonePersons = (s) => {
  const ids = s.persons.map((p) => p.id)
  return s.parts.person_ids?.some((id) => !ids.includes(id)) ? { person_ids: ids } : {}
}

const filled = (parts) => Object.fromEntries(Object.entries(parts).filter(([, v]) => Object.keys(v).length))

// One judgement as the server takes it. `card` only matters for 'accept'.
export const judgementOf = (s, verdict, card = newCard(s)) => {
  const judgement = { id: s.id, version: s.version, verdict }
  if (verdict !== 'accept') return judgement
  if (card.draft) return { ...judgement, ...filled({ parts: editedParts(s, card.draft), without_clips: card.without }) }
  return { ...judgement, ...filled({ parts: card.picks.person_ids === 'now' ? {} : withoutGonePersons(s), choose: card.picks }) }
}

// {judged, left}: a change with two texts to choose from can't be accepted among others.
export const batchOf = (suggestions, verdict) => {
  const alone = (s) => verdict === 'accept' && s.choose.length > 0
  return { judged: suggestions.filter((s) => !alone(s)), left: suggestions.filter(alone) }
}

const DONE = { accept: 'Accepted', not_yet: 'Not yet', never: 'Never', take_back: 'Taken back' }
export const judgementLabel = (verdict, suggestions) =>
  `${DONE[verdict]}: ${suggestions.length === 1 ? suggestions[0].name : `${suggestions.length} suggestions`}`

// The judgements that undo those with these results. When two belong to one entry, the later goes first.
export const undoOf = (results) =>
  results.filter((r) => r.ok).map(({ suggestion: { id, version } }) => ({ id, version, verdict: 'undo' })).reverse()

// ---- what came of it ----

const refusal = (name, { code, error, suggestion }) => {
  if (code === 'judged' && suggestion?.judged) return `${fateOf({ ...suggestion, name })} Your verdict was not used.`
  if (code === 'outdated') return `"${name}" changed meanwhile: look at it again.`
  return `"${name}": ${error}`
}

// What to tell the admin about the results for `suggestions`, or null. `left`: those that were
// marked too and not sent. `inFront`: a single one is still in front of the admin.
export const messageOf = (suggestions, results, left = [], inFront = true) => {
  const alone = suggestions.length === 1 && !left.length
  if (alone && inFront && results[0].code === 'outdated' && isWaiting(suggestions[0])) return null // it stays open and says so itself
  const refused = results.flatMap((r, i) => (r.ok ? [] : [refusal(suggestions[i].name, r)]))
  const two = left.map((s) => `"${s.name}" has two texts to choose from: judge it alone.`)
  const lines = [...refused, ...two]
  if (!lines.length) return null
  if (alone) return lines[0]
  return [`${results.length - refused.length} of ${suggestions.length + left.length} done.`, ...lines].join(' ')
}

// The same for the results of an undo; `names` maps the ids of what was undone.
export const undoMessageOf = (names, results) =>
  results
    .filter((r) => !r.ok)
    .map((r) => {
      const name = names.get(r.id || r.entry_id)
      return `Could not undo "${name}": ${r.code === 'judged' && r.suggestion?.judged ? fateOf({ ...r.suggestion, name }) : r.error}`
    })
    .join(' ') || null

// Said when something is asked of what is being stored just now.
export const notUsedMessage = (label) => `Your last key or click was not used: "${label}" was still being saved.`

const READING = 3000 // ms a message stays at least, however fast the next verdicts come

// The message to show once something is stored that came to `next`, in place of `now`; both are
// {text, waitingId, at: when it was said} or null. `asked`: when the admin asked for it. They have
// read what stood there long enough by then; the rest stays.
export const messageAfter = (now, asked, next) => {
  const unread = now && asked - now.at < READING ? now : null
  if (!unread || !next) return next || unread
  return { ...next, text: `${unread.text} ${next.text}`, waitingId: next.waitingId || unread.waitingId }
}
