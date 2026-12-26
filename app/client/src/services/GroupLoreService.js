import Api from './Api'

const BASE = '/api/admin/group-lore'
const entryUrl = (id) => `${BASE}/entries/${encodeURIComponent(id)}`

// Group Lore, admin only. The shape of an entry stands in the server's group_lore/routes.py.
// Everything that writes to an entry answers with it; a refusal is 400 or 404 {error}.
const service = {
  // -> {note, terms, hash, entries}
  get() {
    return Api().get(BASE)
  },
  // The entries that list the clip -> {entries}
  ofClip(videoId) {
    return Api().get(`${BASE}/entries`, { params: { video_id: videoId } })
  },
  // `parts`: {kind, name, explanation, spellings, misheard, person_ids}
  add(parts) {
    return Api().post(`${BASE}/entries`, parts)
  },
  // Only the parts to change.
  edit(id, parts) {
    return Api().put(entryUrl(id), parts)
  },
  delete(id) {
    return Api().delete(entryUrl(id))
  },
  // The clip doesn't show this gag, and the agent never adds it to it again.
  removeClip(id, videoId) {
    return Api().delete(`${entryUrl(id)}/clips/${encodeURIComponent(videoId)}`)
  },
  // An admin has looked at these new clips of the entry.
  markSeen(id, videoIds) {
    return Api().put(`${entryUrl(id)}/clips/seen`, { video_ids: videoIds })
  },
}

export default service
