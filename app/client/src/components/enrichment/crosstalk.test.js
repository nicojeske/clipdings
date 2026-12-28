import { describe, expect, it } from 'vitest'
import { currentWords, followedTurn, overlapIndexes } from './crosstalk'

const w = (text, speaker, start, end) => ({ text, speaker, start, end })
const t = (speaker, start, end) => ({ speaker, start, end })
const said = (words, at) => currentWords(words, at).map((x) => x.text)

describe('currentWords', () => {
  // ana keeps talking while ben interjects; cleo joins in at 2
  const words = [w('so', 'ana', 0, 1), w('ja', 'ben', 0.5, 0.8), w('then', 'ana', 1, 2.5), w('no', 'ben', 2, 3), w('wait', 'cleo', 2.2, 3)]

  it('keeps the word of whoever goes on talking through an interjection', () => {
    expect(said(words, 0.6)).toEqual(['so', 'ja'])
    expect(said(words, 1.2)).toEqual(['ja', 'then'])
  })
  it('has one word for each of three people talking at once, earliest first', () => {
    expect(said(words, 2.4)).toEqual(['then', 'no', 'wait'])
  })
  it('moves on at the instant a touching word starts', () => {
    const touching = [w('a', 'ana', 0, 1), w('b', 'ana', 1, 2)]
    expect(said(touching, 0.99)).toEqual(['a'])
    expect(said(touching, 1)).toEqual(['b'])
  })
  it('keeps a word for a second of silence, then has none until the next', () => {
    const paused = [w('a', 'ana', 0, 1), w('b', 'ana', 4, 5)]
    expect(said(paused, 1.9)).toEqual(['a'])
    expect(said(paused, 2.1)).toEqual([])
    expect(said(paused, 4)).toEqual(['b'])
  })
  it('has none before the first word', () => expect(said(words, -1)).toEqual([]))
})

describe('overlapIndexes', () => {
  it('points an interjection at the turn it runs over, and only that', () => {
    expect(overlapIndexes([t('ana', 0, 9), t('ben', 2, 3), t('ben', 6, 7), t('ana', 12, 13)])).toEqual([-1, 0, 0, -1])
  })
  it('points at the closest of several running turns', () => {
    expect(overlapIndexes([t('ana', 0, 5), t('ben', 1, 5), t('cleo', 2, 3)])).toEqual([-1, 0, 1])
  })
  it('does not count turns that touch', () => {
    expect(overlapIndexes([t('ana', 0, 1), t('ben', 1, 2)])).toEqual([-1, -1])
  })
})

describe('followedTurn', () => {
  it('stays with the earlier turn through interjections', () => {
    const turns = [t('ana', 0, 10), t('ben', 2, 3), t('cleo', 2.5, 4), t('ben', 11, 12)]
    expect([1, 2.7, 3.5, 9, 11].map((at) => followedTurn(turns, at))).toEqual([0, 0, 0, 0, 3])
  })
  it('moves to the turn still running once the earlier one has ended', () => {
    const turns = [t('ana', 0, 3), t('ben', 1, 6), t('cleo', 2, 5)]
    expect([2.5, 3.5, 5.5].map((at) => followedTurn(turns, at))).toEqual([0, 1, 1])
  })
  it('goes on at once when turns touch', () => {
    const turns = [t('ana', 0, 1), t('ben', 1, 2)]
    expect([0.9, 1].map((at) => followedTurn(turns, at))).toEqual([0, 1])
  })
  it('stays where it was in a pause between turns, not on an interjection that is long over', () => {
    const turns = [t('ana', 0, 10), t('ben', 2, 3), t('ana', 15, 16)]
    expect([12, 15, 99].map((at) => followedTurn(turns, at))).toEqual([0, 2, 2])
  })
  it('never goes back while time runs on', () => {
    // Many overlapping turns of three people, ordered by start.
    const turns = Array.from({ length: 200 }, (_, i) => t(`s${i % 3}`, i * 1.1, i * 1.1 + [0.4, 6, 1.5, 3, 0.2][i % 5]))
    let last = -1
    for (let at = 0; at < 230; at += 0.05) {
      const now = followedTurn(turns, at)
      expect(now).toBeGreaterThanOrEqual(last)
      last = now
    }
    expect(last).toBeGreaterThan(190)
  })
  it('is -1 before the first turn and without any', () => {
    expect(followedTurn([t('ana', 1, 2)], 0.5)).toBe(-1)
    expect(followedTurn([], 3)).toBe(-1)
  })
})
