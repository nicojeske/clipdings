// The rules for reading Crosstalk, shared by the clip page's Transcript and the transcript editor.
// Words are {speaker, start, end}, turns are {speaker, start, end} ordered by start; both may overlap.

const HIGHLIGHT_GRACE_S = 1 // a word stops being current this long after it ended (silence)

// The words being spoken at source second t, earliest first: per Speaker the last word that has
// started, until HIGHLIGHT_GRACE_S after it ended. Empty before the first word.
export const currentWords = (words, t) => {
  const latest = new Map()
  for (const w of words) {
    const seen = latest.get(w.speaker)
    if (w.start <= t && (!seen || w.start >= seen.start)) latest.set(w.speaker, w)
  }
  return [...latest.values()].filter((w) => t <= w.end + HIGHLIGHT_GRACE_S).sort((a, b) => a.start - b.start)
}

// For each turn, the index of the closest earlier turn it overlaps in time, or -1.
// Such a turn is indented and labelled "over <name>".
export const overlapIndexes = (turns) =>
  turns.map((tu, k) => {
    for (let j = k - 1; j >= 0; j--) if (turns[j].end > tu.start) return j
    return -1
  })

// Index of the turn a list follows at source second t: the earliest one still running, and in a
// pause between turns the one that ended last. -1 before the first turn. It goes by whole turns and
// not by the current words, so it never goes back while time runs on: a Speaker who falls silent
// for a moment within a turn would otherwise lose the list to an interjection and take it back.
export const followedTurn = (turns, t) => {
  let last = -1
  for (let i = 0; i < turns.length && turns[i].start <= t; i++) {
    if (t < turns[i].end) return i
    if (last < 0 || turns[i].end > turns[last].end) last = i
  }
  return last
}
