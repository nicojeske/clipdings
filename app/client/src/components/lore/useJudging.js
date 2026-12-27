import React from 'react'
import {
  acceptLabel, blockedBy, cardFor as cardOn, judgementLabel, judgementOf, messageAfter, messageOf, newCard, notUsedMessage, pickText, strikeClip,
  toggleEdit, undoMessageOf, undoOf,
} from './judging'

const messageOn = (text, waitingId) => (text ? { text, waitingId, at: Date.now() } : null)

// Judging, for all views of the Group Lore page together, so that edits, the undo and the line
// about what happened outlast a change of the view. `judge`, `remove` and `wrote` are useGroupLore's.
//
// What is asked for is stored one after the other, so a verdict on the next suggestion can be given
// while the last one is still on its way. What is being stored itself takes nothing more until that
// is done, and the admin is told so.
export const useJudging = ({ judge: send, remove, wrote }) => {
  const [cards, setCards] = React.useState({}) // by suggestion id, see judging.js
  const [history, setHistory] = React.useState([]) // [{label, names, judgements | entry}], the last one is undone first
  const [message, setMessage] = React.useState(null) // {text, at, waitingId?: another suggestion it is about}
  const [saving, setSaving] = React.useState([]) // [{ids, verdict, label}] what is being stored, as the page shows it
  const jobs = React.useRef([]) // the same as of this moment
  const last = React.useRef(Promise.resolve()) // done once all of it is
  const front = React.useRef(null) // id of the one suggestion on the page, null where there are several
  const known = React.useRef(new Set()) // ids judged here, or by somebody else and that was said

  const did = (step) => setHistory((all) => [...all, step])
  const say = React.useCallback((text, waitingId) => setMessage(messageOn(text, waitingId)), [])

  // A job is over once the page shows what came of it: until then a key would act on what is old.
  React.useLayoutEffect(() => {
    jobs.current = jobs.current.filter((job) => !job.done || saving.includes(job))
  }, [saving])

  const cardFor = (s, card) => cardOn(s, card, wrote(s.current?.version))
  const notUsed = (job) => say(notUsedMessage(job.label))
  const jobOf = (ids) => jobs.current.find((job) => job.ids.some((id) => ids.includes(id)))

  // Do `work(tell)` for the suggestions or entries `ids` when its turn comes -> what it gives, or
  // null at once when one of them is being stored. `tell(text, waitingId)` says what came of it.
  const inTurn = (ids, verdict, label, work) => {
    const under = jobOf(ids)
    if (under) {
      notUsed(under)
      return Promise.resolve(null)
    }
    const job = { ids, verdict, label }
    const asked = Date.now()
    jobs.current = [...jobs.current, job]
    setSaving((all) => [...all, job])
    const tell = (text, waitingId) => setMessage((now) => messageAfter(now, asked, messageOn(text, waitingId)))
    const result = last.current.then(() => work(tell))
    const over = () => {
      job.done = true
      setSaving((all) => all.filter((x) => x !== job))
    }
    last.current = result.then(over, over)
    return result
  }

  const open = React.useCallback((s) => setCards((all) => (all[s.id] ? all : { ...all, [s.id]: newCard(s) })), [])
  const change = (s, fn) => {
    const under = jobOf([s.id])
    if (under) notUsed(under)
    else setCards((all) => ({ ...all, [s.id]: fn(cardFor(s, all[s.id])) }))
  }

  // Judge these; `left` were marked too but can't be judged with others. -> the results or null
  const judge = (suggestions, verdict, left = []) => {
    const sent = suggestions.map((s) => judgementOf(s, verdict, cardFor(s, cards[s.id])))
    return inTurn(suggestions.map((s) => s.id), verdict, judgementLabel(verdict, suggestions), async (tell) => {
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
      const inFront = !front.current || front.current === suggestions[0]?.id
      tell(messageOf(suggestions, results, left, inFront), results.find((r) => r.waiting_id)?.waiting_id)
      return results
    })
  }

  // Delete an entry by hand, and take that back.
  const removeEntry = (entry) =>
    inTurn([entry.id], 'delete', `Deleted: ${entry.name}`, async (tell) => {
      if (!(await remove(entry))) return null
      did({ label: `Deleted: ${entry.name}`, names: new Map([[entry.id, entry.name]]), judgements: [{ entry_id: entry.id, verdict: 'take_back' }] })
      tell(null)
      return true
    })
  const restoreEntry = (entry) =>
    inTurn([entry.id], 'take_back', `Taken back: ${entry.name}`, async (tell) => {
      const results = await send([{ entry_id: entry.id, verdict: 'take_back' }])
      if (!results) return null
      if (results[0].ok) did({ label: `Taken back: ${entry.name}`, names: new Map([[entry.id, entry.name]]), entry })
      tell(results[0].ok ? null : `"${entry.name}": ${results[0].error}`)
      return results[0].ok
    })

  // -> the results of what was undone, or null
  const undo = async () => {
    if (jobs.current.length) return notUsed(jobs.current[0]) // what it would undo is not the last thing any more
    const step = history[history.length - 1]
    if (!step) return null
    return inTurn([...step.names.keys()], 'undo', `Undo of ${step.label}`, async (tell) => {
      const results = step.entry ? (await remove(step.entry)) && [] : await send(step.judgements)
      if (!results) return null
      results.filter((r) => r.ok).forEach((r) => known.current.delete(r.id))
      setHistory((all) => all.filter((x) => x !== step))
      tell(undoMessageOf(step.names, results), results.find((r) => r.waiting_id)?.waiting_id)
      return results
    })
  }

  // The verdict on it that is being stored.
  const savingOf = (id) => saving.find((job) => job.ids.includes(id))?.verdict

  return {
    message, say, undo, judge, open, removeEntry, restoreEntry,
    isSaving: saving.length > 0,
    savingOf,
    setFront: React.useCallback((id) => { front.current = id }, []),
    lastDone: history[history.length - 1]?.label || null,
    isKnown: (id) => known.current.has(id),
    // All there is to do with a suggestion that waits, and its card.
    controlsOf: (s) => {
      const card = cardFor(s, cards[s.id])
      const blocked = blockedBy(s, card)
      return {
        card, blocked, saving: savingOf(s.id), acceptLabel: acceptLabel(s, card),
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
