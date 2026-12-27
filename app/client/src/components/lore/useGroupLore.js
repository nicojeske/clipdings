import React from 'react'
import { GroupLoreService } from '../../services'
import { changedParts, editOn, newClipIds, partsOf } from './loreModel'
import { isWaiting, readSuggestion } from './suggestionModel'
import { waitingCount } from './useWaitingCount'

const reason = (err) => err.response?.data?.error || 'Could not reach the server.'
// Added to the server's reason when an entry is gone that was being edited.
const DRAFT_KEPT = { deleted: ' Your text is kept until then.', removed: ' Your text is still in the form.' }
const MOST = 500 // judgements the server takes at once

// Group Lore and its suggestions as the server has them, and the writes to them. Every write reads
// all of it again: the length of the note changes too, an edited entry can make a suggestion
// disappear, and another admin may have been at work. A write gives what the server answered, or
// null when it was refused; `error` then says why.
export const useGroupLore = () => {
  const [raw, setRaw] = React.useState(null) // {entries, noteLength, persons, suggestions, deletedEntries}
  const [error, setError] = React.useState(null)
  const latest = React.useRef(0)
  const versions = React.useRef(new Set()) // of the entries as they were saved here

  const load = React.useCallback(async () => {
    const n = ++latest.current
    try {
      const [{ data: lore }, { data }] = await Promise.all([GroupLoreService.get(), GroupLoreService.suggestions()])
      if (n !== latest.current) return
      setRaw({
        entries: lore.entries, noteLength: lore.note.length, persons: data.persons, suggestions: data.suggestions, deletedEntries: data.deleted_entries,
      })
      waitingCount.set(data.suggestions.filter(isWaiting).length)
    } catch (err) {
      if (n === latest.current) setError(reason(err))
    }
  }, [])
  React.useEffect(() => {
    load()
  }, [load])

  const actions = React.useMemo(() => {
    const write = async (request) => {
      let answer
      try {
        answer = await request
      } catch (err) {
        setError(reason(err))
        return null
      }
      await load()
      return answer.data || true
    }
    return {
      add: (draft) => write(GroupLoreService.add(partsOf(draft))),
      // Save an edit (loreModel.js). When somebody changed the entry meanwhile and none of what they
      // wrote would be lost, both hold; else nothing is saved, and the form shows what is newer.
      edit: async (entry, edit) => {
        let onNow = { ...edit, newer: null } // what was newer before, the admin has seen
        for (;;) {
          try {
            const { data } = await GroupLoreService.edit(entry.id, { ...changedParts(onNow.base, onNow.draft), version: onNow.base.version })
            versions.current.add(data.version)
            await load()
            return data
          } catch (err) {
            const { code, entry: now } = err.response?.data || {}
            if (code === 'outdated') onNow = editOn(now, onNow)
            else setError(reason(err) + (DRAFT_KEPT[code] || ''))
            if (code === 'outdated' && !onNow.newer.length) continue
            if (code === 'outdated' || code === 'deleted') await load()
            return null
          }
        }
      },
      wrote: (version) => versions.current.has(version),
      remove: (entry) => write(GroupLoreService.delete(entry.id)),
      removeClip: (entry, videoId) => write(GroupLoreService.removeClip(entry.id, videoId)),
      markSeen: (entry) => write(GroupLoreService.markSeen(entry.id, newClipIds(entry))),
      // The results, one for each judgement. The suggestions are in their new state at once, the
      // entries follow: the next one can be judged meanwhile.
      judge: async (judgements) => {
        const results = []
        try {
          for (let i = 0; i < judgements.length; i += MOST) {
            const { data } = await GroupLoreService.judge(judgements.slice(i, i + MOST))
            results.push(...data.results)
            waitingCount.set(data.waiting)
          }
        } catch (err) {
          setError(reason(err))
          if (!results.length) return null
        }
        const now = new Map(results.filter((r) => 'suggestion' in r).map((r) => [r.id, r.suggestion]))
        setRaw((all) => ({ ...all, suggestions: all.suggestions.flatMap((s) => (now.has(s.id) ? now.get(s.id) || [] : s)) }))
        load()
        return results
      },
    }
  }, [load])

  const lore = React.useMemo(
    () => raw && { ...raw, suggestions: raw.suggestions.map((s) => readSuggestion(s, raw.entries, raw.persons)) },
    [raw],
  )
  return { lore, error, clearError: () => setError(null), reload: load, ...actions }
}
