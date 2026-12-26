import React from 'react'
import { GroupLoreService, PersonService } from '../../services'
import { changedParts, newClipIds, partsOf } from './loreModel'

const reason = (err) => err.response?.data?.error || 'Could not reach the server.'

// Group Lore as the server has it, and the writes to it. Every write reads all of it again, since
// the length of the note changes too and another admin may have been at work. A write gives what
// the server answered, or null when it was refused; `error` then says why.
export const useGroupLore = () => {
  const [lore, setLore] = React.useState(null) // {entries, noteLength, persons}
  const [error, setError] = React.useState(null)
  const latest = React.useRef(0)

  const load = React.useCallback(async () => {
    const n = ++latest.current
    try {
      const [{ data }, persons] = await Promise.all([GroupLoreService.get(), PersonService.list()])
      if (n !== latest.current) return
      setLore({ entries: data.entries, noteLength: data.note.length, persons: persons.data.map(({ id, name }) => ({ id, name })) })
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
      edit: (entry, draft) => write(GroupLoreService.edit(entry.id, changedParts(entry, draft))),
      remove: (entry) => write(GroupLoreService.delete(entry.id)),
      removeClip: (entry, videoId) => write(GroupLoreService.removeClip(entry.id, videoId)),
      markSeen: (entry) => write(GroupLoreService.markSeen(entry.id, newClipIds(entry))),
    }
  }, [load])

  return { lore, error, clearError: () => setError(null), reload: load, ...actions }
}
