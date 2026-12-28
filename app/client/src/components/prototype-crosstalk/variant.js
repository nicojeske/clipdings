// PROTOTYPE, throwaway (#100). Never merge. Which variant the page shows, and what the variants work out.
import { useSearchParams } from 'react-router-dom'

export const VARIANTS = {
  A: 'As it is today',
  B: 'Smallest change',
  C: 'Two sides, repeats marked',
}
export const useVariant = () => {
  const [q] = useSearchParams()
  return VARIANTS[q.get('variant')] ? q.get('variant') : 'A'
}

// {turn index: word index} of every Speaker who is talking at t (per Speaker the last word that has started).
export const speakingNow = (turns, t, grace) => {
  const latest = new Map()
  turns.forEach((turn, ti) =>
    turn.words.forEach((w, wi) => {
      const seen = latest.get(turn.speaker)
      if (w.start <= t && (!seen || w.start >= seen.w.start)) latest.set(turn.speaker, { ti, wi, w })
    }),
  )
  const on = [...latest.values()].filter((x) => t <= x.w.end + grace)
  return new Map(on.map((x) => [x.ti, x.wi]))
}

const bare = (s) => s.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '')
const distance = (a, b) => {
  let row = Array.from({ length: b.length + 1 }, (_, i) => i)
  for (let i = 1; i <= a.length; i++) {
    const next = [i]
    for (let j = 1; j <= b.length; j++) next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1))
    row = next
  }
  return row[b.length]
}
const alike = (a, b) => a && b && distance(a, b) <= Math.floor(Math.max(a.length, b.length) / 3)

// Ids of Mic words that a friend says at the same moment: most likely their voice out of the loudspeakers.
const NEAR_S = 0.4
export const repeatedIds = (words) => {
  const voice = words.filter((w) => w.speaker !== 'mic')
  return new Set(
    words.filter((w) => w.speaker === 'mic' && voice.some((v) => Math.abs(v.start - w.start) <= NEAR_S && alike(bare(v.text), bare(w.text)))).map((w) => w.id),
  )
}
