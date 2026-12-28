import { describe, expect, it } from 'vitest'
import { buildTimeline, itemTitle, mergeLanes, nearestItem } from './clipTimeline'

const ctx = {
  clip: { duration: 60 },
  visual: {
    key_moment: { setup_start: 10, payoff: 20, reaction_end: 30 },
    visual_events: [{ t: 15, type: 'kill', desc: 'a kill' }],
  },
  audio_cues: [
    { t: 5, source: 'ebur128', kind: 'loudness_jump' },
    { t: 18, end: 20, source: 'scribe', kind: 'laughter' },
    { t: 22, source: 'ebur128', kind: 'loudness_jump' },
  ],
}

describe('itemTitle', () => {
  it('says which Track a cue comes from', () => {
    expect(itemTitle('cue', { t: 5, kind: 'loudness_jump', track: 'game' })).toBe('0:05 loudness_jump (Game)')
    expect(itemTitle('cue', { t: 18, end: 20, kind: 'laughter', track: 'voice' })).toBe('0:18 laughter (Voice)')
  })
  it('leaves it out when it is not known', () => {
    expect(itemTitle('cue', { t: 5, kind: 'loudness_jump' })).toBe('0:05 loudness_jump')
    expect(itemTitle('cue', { t: 7, kind: 'cheer', desc: 'cheering' })).toBe('0:07 cheer: cheering')
  })
})

describe('buildTimeline', () => {
  it('builds the Key Moment, events and one lane per source with cues', () => {
    const tl = buildTimeline(ctx, null)
    expect(tl.keyMoment).toMatchObject({ start: 10, payoff: 20, end: 30 })
    expect(tl.events).toHaveLength(1)
    expect(tl.lanes.map((l) => l.source)).toEqual(['ebur128', 'scribe'])
    expect(tl.lanes[0].cues).toHaveLength(2)
  })
  it('spans the whole source and marks items outside the trim', () => {
    const tl = buildTimeline(ctx, { start: 12, end: 25 })
    expect(tl.range).toEqual({ start: 0, end: 60 })
    expect(tl.events[0].outside).toBe(false)
    expect(tl.lanes[0].cues.map((c) => c.outside)).toEqual([true, false])
  })
  it('omits missing parts and falls back to the latest item for the end', () => {
    const tl = buildTimeline({ clip: {}, visual: null, audio_cues: [{ t: 7, source: 'gemini', kind: 'cheer' }] }, null)
    expect(tl.keyMoment).toBeNull()
    expect(tl.events).toEqual([])
    expect(tl.range.end).toBe(7)
  })
})

describe('mergeLanes', () => {
  it('flattens every source into one time-sorted row with source kinds and titles', () => {
    const items = mergeLanes(buildTimeline(ctx, { start: 12, end: 25 }))
    expect(items.map((i) => [i.t, i.kind])).toEqual([
      [5, 'cue'],
      [10, 'key'],
      [15, 'event'],
      [18, 'cue'],
      [20, 'payoff'],
      [22, 'cue'],
    ])
    expect(items.find((i) => i.kind === 'event').title).toBe('0:15 kill: a kill')
    expect(items[0].outside).toBe(true)
    expect(items[3].source).toBe('scribe')
    expect(items[3].title).toBe('0:18 laughter')
  })
  it('names the Track in the narrow row too', () => {
    const cues = [{ t: 18, end: 20, source: 'scribe', kind: 'laughter', track: 'mic' }]
    expect(mergeLanes(buildTimeline({ clip: {}, audio_cues: cues }, null))[0].title).toBe('0:18 laughter (Mic)')
  })
  it('is empty without items', () => {
    expect(mergeLanes(buildTimeline({ clip: {}, audio_cues: [] }, null))).toEqual([])
  })
})

describe('nearestItem', () => {
  const items = mergeLanes(buildTimeline(ctx, null))
  it('picks the closest item to the tapped second', () => {
    expect(nearestItem(items, 15.4, 2).kind).toBe('event')
    expect(nearestItem(items, 22.5, 2).t).toBe(22)
  })
  it('prefers a point item over the Key Moment span it sits inside', () => {
    expect(nearestItem(items, 15, 2).kind).toBe('event')
  })
  it('falls back to the Key Moment span when tapped inside it away from other items', () => {
    expect(nearestItem(items, 27, 0.5).kind).toBe('key')
  })
  it('returns null when nothing is within the tolerance', () => {
    expect(nearestItem(items, 40, 2)).toBeNull()
    expect(nearestItem([], 1, 5)).toBeNull()
  })
})

describe('laughs of both sides at once', () => {
  const laugh = (t, end, track) => ({ t, end, source: 'scribe', kind: 'laughter', track })
  const titles = (...cues) => mergeLanes(buildTimeline({ clip: { duration: 60 }, audio_cues: cues }, null)).map((it) => it.title)

  it('each names the other one too, since one bar can cover the other', () => {
    const both = '0:14 laughter (Voice) · 0:15 laughter (Mic)'
    expect(titles(laugh(14, 18, 'voice'), laugh(15, 16, 'mic'))).toEqual([both, both])
  })

  it('stand alone when they only follow each other, or come from one side', () => {
    expect(titles(laugh(14, 15, 'mic'), laugh(15, 16, 'voice'))).toEqual(['0:14 laughter (Mic)', '0:15 laughter (Voice)'])
    expect(titles(laugh(14, 16, 'mic'), laugh(15, 17, 'mic'))).toEqual(['0:14 laughter (Mic)', '0:15 laughter (Mic)'])
    expect(titles(laugh(14, 16), laugh(15, 17))).toEqual(['0:14 laughter', '0:15 laughter'])
  })
})
