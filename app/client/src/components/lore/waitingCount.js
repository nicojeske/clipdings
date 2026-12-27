// How many Lore Suggestions wait. A store of its own, since the sidebar shows it on every page and
// the Group Lore page changes it. `ask` gets the number from the server.
export const createWaitingCount = (ask) => {
  let value = null // null: not known yet
  let latest = 0
  const subs = new Set()
  const set = (n) => {
    latest += 1 // an answer to an older question no longer counts
    if (n === value) return
    value = n
    subs.forEach((fn) => fn())
  }
  return {
    get: () => value,
    set,
    subscribe: (fn) => {
      subs.add(fn)
      return () => subs.delete(fn)
    },
    refresh: async () => {
      const asked = ++latest
      try {
        const n = await ask()
        if (asked === latest) set(n)
      } catch {
        // it stays what it was
      }
    },
  }
}
