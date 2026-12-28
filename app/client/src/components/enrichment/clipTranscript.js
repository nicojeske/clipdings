// Pure helpers for the Transcript tab: grouping words into turns, locating the current words and
// windowing a long list of variable-height turns. Times are source seconds (see clipSeek.js).
import { currentWords } from './crosstalk'
import { MIC } from './speakerStyle'

// Turns with their words. The flat, time-sorted words are split to turns by time and Speaker (turns
// of different Speakers may overlap: Crosstalk); `unsure` marks a word the transcription may have misheard
// (the server decides the threshold).
export const groupTurns = (transcript) => {
  const turns = (transcript && transcript.turns) || []
  const words = (transcript && transcript.words) || []
  const out = turns.map((t, i) => ({ id: i, speaker: t.speaker, start: t.start, end: t.end, words: [] }))
  const at = new Map() // speaker -> index of the turn the next word of that Speaker is looked for from
  for (const w of words) {
    const mine = out.filter((t) => t.speaker === w.speaker)
    const own = mine.length ? mine : out // a word with no Speaker of its own turns joins by time alone
    let i = at.get(w.speaker) || 0
    while (i < own.length - 1 && w.start > own[i].end + 1e-6) i++
    at.set(w.speaker, i)
    if (own[i]) own[i].words.push({ text: w.text, start: w.start, end: w.end, unsure: !!w.unsure })
  }
  return out
}

// Map of turn index -> index of the word being spoken in it at source second t (see currentWords).
export const currentWordsByTurn = (turns, t) => {
  const words = turns.flatMap(({ speaker, words }, turn) => words.map((w, word) => ({ speaker, start: w.start, end: w.end, turn, word })))
  return new Map(currentWords(words, t).map((w) => [w.turn, w.word]))
}

// Prefix sums of heights: offsets[i] is the top of item i, offsets[n] the total height.
export const buildOffsets = (heights) => {
  const o = [0]
  for (const h of heights) o.push(o[o.length - 1] + h)
  return o
}

// Half-open [from, to) item range intersecting the viewport, widened by `overscan` items.
export const visibleRange = (offsets, scrollTop, viewportH, overscan = 3) => {
  const n = offsets.length - 1
  if (n <= 0) return { from: 0, to: 0 }
  const find = (y) => {
    let lo = 0
    let hi = n - 1
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1
      if (offsets[mid] <= y) lo = mid
      else hi = mid - 1
    }
    return lo
  }
  const first = find(Math.max(0, scrollTop))
  const last = find(Math.max(0, scrollTop + viewportH - 1))
  return { from: Math.max(0, first - overscan), to: Math.min(n, last + 1 + overscan) }
}

const WORD_PX = 48 // rough average width of a word plus its gap
const LINE_PX = 22
const TURN_CHROME_PX = 34 // Speaker label row plus spacing

// Layout of a turn: its Speaker's colour bar and the gap after it, and the indent of one that runs over another.
export const TURN_BAR_PX = 3
export const TURN_GAP_PX = 8
export const TURN_INDENT_PX = 24

// Height guess for a turn that has not been measured yet, in a list `width` px wide.
export const estimateHeight = (turn, width, indented = false) => {
  const textWidth = (width || 300) - TURN_BAR_PX - TURN_GAP_PX - (indented ? TURN_INDENT_PX : 0)
  const perLine = Math.max(1, Math.floor(textWidth / WORD_PX))
  return TURN_CHROME_PX + Math.max(1, Math.ceil(turn.words.length / perLine)) * LINE_PX
}

// "Ana" for a named Speaker, "Recorder" for an unnamed Mic, "Speaker N" for the others (speaker_0, speaker_1, ...).
export const speakerName = (speaker, label) => {
  if (speaker && speaker.status === 'confirmed' && speaker.name) return speaker.name
  const l = (speaker && speaker.label) || label
  if (l === MIC) return 'Recorder'
  const m = /(\d+)$/.exec(l || '')
  return m ? `Speaker ${Number(m[1]) + 1}` : l || 'Speaker'
}
