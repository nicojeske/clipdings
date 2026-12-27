import React from 'react'
import {
  acceptLabel, blockedBy, cardFor, judgementLabel, judgementOf, messageOf, newCard, pickText, strikeClip, toggleEdit, undoMessageOf, undoOf,
} from './judging'

// Judging, for all views of the Group Lore page together, so that edits, the undo and the line
// about what happened outlast a change of the view. `judge` and `remove` are useGroupLore's.
export const useJudging = ({ judge: send, remove }) => {
  const [cards, setCards] = React.useState({}) // by suggestion id, see judging.js
  const [history, setHistory] = React.useState([]) // [{label, names, judgements | entry}], the last one is undone first
  const [message, setMessage] = React.useState(null) // {text, waitingId?: another suggestion it is about}
  const busy = React.useRef(false)
  const known = React.useRef(new Set()) // ids judged here, or by somebody else and that was said

  const alone = async (work) => {
    if (busy.current) return null
    busy.current = true
    try {
      return await work()
    } finally {
      busy.current = false
    }
  }
  const did = (step) => setHistory((all) => [...all, step])
  const say = React.useCallback((text, waitingId) => setMessage(text ? { text, waitingId } : null), [])

  const open = React.useCallback((s) => setCards((all) => (all[s.id] ? all : { ...all, [s.id]: newCard(s) })), [])
  const change = (s, fn) => setCards((all) => ({ ...all, [s.id]: fn(cardFor(s, all[s.id])) }))

  // Judge these; `left` were marked too but can't be judged with others. -> the results or null
  const judge = (suggestions, verdict, left = []) =>
    alone(async () => {
      const sent = suggestions.map((s) => judgementOf(s, verdict, cardFor(s, cards[s.id])))
      suggestions.forEach((s) => known.current.add(s.id))
      const results = sent.length ? await send(sent) : []
      if (!results) {
        suggestions.forEach((s) => known.current.delete(s.id))
        return null
      }
      results.filter((r) => r.suggestion?.state === 'waiting').forEach((r) => known.current.delete(r.id))
      const done = new Set(results.filter((r) => r.ok).map((r) => r.id))
      setCards((all) => ({
        ...all,
        ...Object.fromEntries(suggestions.map((s) => [s.id, cardFor(s, all[s.id])])), // so that one that is newer by now says so
        ...Object.fromEntries([...done].map((id) => [id, undefined])),
      }))
      const judged = suggestions.filter((s) => done.has(s.id))
      if (judged.length) did({ label: judgementLabel(verdict, judged), names: new Map(judged.map((s) => [s.id, s.name])), judgements: undoOf(results) })
      say(messageOf(suggestions, results, left), results.find((r) => r.waiting_id)?.waiting_id)
      return results
    })

  // Delete an entry by hand, and take that back.
  const removeEntry = (entry) =>
    alone(async () => {
      if (!(await remove(entry))) return null
      did({ label: `Deleted: ${entry.name}`, names: new Map([[entry.id, entry.name]]), judgements: [{ entry_id: entry.id, verdict: 'take_back' }] })
      say(null)
      return true
    })
  const restoreEntry = (entry) =>
    alone(async () => {
      const results = await send([{ entry_id: entry.id, verdict: 'take_back' }])
      if (!results) return null
      if (results[0].ok) did({ label: `Taken back: ${entry.name}`, entry })
      say(results[0].ok ? null : `"${entry.name}": ${results[0].error}`)
      return results[0].ok
    })

  // -> the results of what was undone, or null
  const undo = () =>
    alone(async () => {
      const last = history[history.length - 1]
      if (!last) return null
      const results = last.entry ? (await remove(last.entry)) && [] : await send(last.judgements)
      if (!results) return null
      results.filter((r) => r.ok).forEach((r) => known.current.delete(r.id))
      setHistory((all) => all.filter((step) => step !== last))
      say(undoMessageOf(last.names, results), results.find((r) => r.waiting_id)?.waiting_id)
      return results
    })

  return {
    message, say, undo, judge, open, removeEntry, restoreEntry,
    lastDone: history[history.length - 1]?.label || null,
    isKnown: (id) => known.current.has(id),
    // All there is to do with a suggestion that waits, and its card.
    controlsOf: (s) => {
      const card = cardFor(s, cards[s.id])
      const blocked = blockedBy(s, card)
      return {
        card, blocked, acceptLabel: acceptLabel(s, card),
        accept: () => !blocked && judge([s], 'accept'),
        notYet: () => judge([s], 'not_yet'),
        never: () => judge([s], 'never'),
        edit: () => s.type !== 'removal' && change(s, (c) => toggleEdit(s, c)),
        setDraft: (draft) => change(s, (c) => ({ ...c, draft })),
        pick: (part, which) => change(s, (c) => pickText(s, c, part, which)),
        strike: (clip) => change(s, (c) => strikeClip(c, clip.video_id)),
        closeNotice: () => change(s, (c) => ({ ...c, notice: null })),
      }
    },
  }
}
