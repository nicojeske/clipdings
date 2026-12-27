import { describe, expect, it } from 'vitest'
import {
  changedParts, citationLabel, cueOfWords, draftOf, editOn, emptyDraft, entryPath, evidenceText, homeOf, lorePages, newClipIds, newEdit, originText, partsOf,
  playFrom, problem, searchPages, sections, startPage, watchPath, WHOLE_GROUP, wordsOrigin,
} from './loreModel'

const ana = { id: 1, name: 'Ana' }
const bo = { id: 2, name: 'Bo' }
const cy = { id: 3, name: 'Cy' }
const entry = (id, kind, persons = [], more = {}) => ({
  id, kind, name: id, explanation: '', spellings: [], misheard: [], persons, clips: [], words: [], ...more,
})
const ids = (page) => page.entries.map((e) => e.id)

describe('the pages of the lore', () => {
  const lamp = entry('lamp', 'gag', [ana])
  const bet = entry('bet', 'gag', [ana, bo])
  const flunk = entry('flunk', 'word')
  const pages = lorePages([lamp, bet, flunk], [ana, bo, cy])

  it('are one per Person, also one without entries, and the whole group last', () => {
    expect(pages.map((p) => [p.key, p.title])).toEqual([[1, 'Ana'], [2, 'Bo'], [3, 'Cy'], [WHOLE_GROUP, 'The whole group']])
  })
  it('have an entry about several Persons on the page of each, and one without on the whole group\'s', () => {
    expect(pages.map(ids)).toEqual([['lamp', 'bet'], ['bet'], [], ['flunk']])
  })
  it('open on the first one with entries, else on the first', () => {
    expect(startPage(lorePages([bet], [cy, bo])).key).toBe(2)
    expect(startPage(lorePages([], [cy, bo])).key).toBe(3)
    expect(startPage(lorePages([], [])).key).toBe(WHOLE_GROUP)
  })
  it('are where an entry is found: its first Person\'s, or the whole group\'s', () => {
    expect(homeOf(bet)).toBe(1)
    expect(homeOf(flunk)).toBe(WHOLE_GROUP)
  })
})

describe('the sections of a page', () => {
  it('are Names, Facts, Gags and Words, without the empty ones', () => {
    const entries = [entry('w', 'word'), entry('g1', 'gag'), entry('p', 'person'), entry('g2', 'gag')]
    expect(sections(entries).map((s) => [s.title, s.entries.map((e) => e.id)])).toEqual([
      ['Names', ['p']], ['Gags', ['g1', 'g2']], ['Words', ['w']],
    ])
  })
})

describe('what waits', () => {
  const lamp = entry('lamp', 'gag', [ana])
  const bet = entry('bet', 'gag', [ana, bo])
  const news = entry('news', 'fact', [cy], { type: 'new' })
  const change = entry('change', 'gag', [cy], { type: 'change', current: bet })
  const pages = lorePages([lamp, bet], [ana, bo, cy], [news, change])

  it('stands on the page where it would land: a change where its entry is', () => {
    expect(pages.map((p) => p.waiting.map((s) => s.id))).toEqual([['change'], ['change'], ['news'], []])
  })
  it('makes a page one to start on', () => {
    expect(startPage(lorePages([], [ana, cy], [news])).key).toBe(3)
  })
  it('has a new one after the entries of its kind, also where there are none yet', () => {
    const shape = (p) => sections(p.entries, p.waiting).map((x) => [x.title, x.entries.map((e) => e.id), x.waiting.map((s) => s.id)])
    expect(shape(pages[2])).toEqual([['Facts', [], ['news']]])
    expect(shape(pages[0])).toEqual([['Gags', ['lamp', 'bet'], []]])
  })
  it('is found by the search too', () => {
    const found = searchPages(pages, 'news')
    expect(found.map((p) => [p.title, p.entries, p.waiting.map((s) => s.id)])).toEqual([['Cy', [], ['news']]])
    expect(searchPages(pages, 'change').map(ids)).toEqual([['bet'], ['bet']])
  })
})

describe('the search', () => {
  const pages = lorePages(
    [
      entry('The lamp', 'gag', [ana], { explanation: 'Somebody always hits it.', spellings: ['die Lampe'], misheard: ['Lampen'] }),
      entry('Flunk', 'word', [], { misheard: ['Funk'] }),
      entry('Öl', 'word', [bo]),
    ],
    [ana, bo, cy],
  )
  const found = (q) => searchPages(pages, q).map((p) => [p.title, ids(p)])

  it('covers the names, explanations, spellings and misheard spellings of all Persons', () => {
    expect(found('LAMPE')).toEqual([['Ana', ['The lamp']]])
    expect(found('lampen')).toEqual([['Ana', ['The lamp']]])
    expect(found('funk')).toEqual([['The whole group', ['Flunk']]])
    expect(found('always')).toEqual([['Ana', ['The lamp']]])
    expect(found('öl')).toEqual([['Bo', ['Öl']]])
  })
  it('finds an entry that has all the words, in any part', () => {
    expect(found('hits  lampen')).toEqual([['Ana', ['The lamp']]])
    expect(found('hits funk')).toEqual([])
  })
  it('finds a Person by name, also one without entries', () => {
    expect(found('ana')).toEqual([['Ana', ['The lamp']]])
    expect(found('cy')).toEqual([['Cy', []]])
  })
  it('for nothing is no search', () => {
    expect(searchPages(pages, '  ')).toBeNull()
  })
})

describe('editing an entry', () => {
  const lamp = entry('The lamp', 'gag', [ana, bo], { explanation: 'e', spellings: ['Lampe'], clips: [{ video_id: 'v' }] })

  it('sends only what was changed, so that nobody else\'s edit is undone', () => {
    const draft = draftOf(lamp)
    expect(changedParts(lamp, draft)).toEqual({})
    expect(changedParts(lamp, { ...draft, spellings: ['Lampe', 'Licht'] })).toEqual({ spellings: ['Lampe', 'Licht'] })
    expect(changedParts(lamp, { ...draft, kind: 'fact', persons: [bo] })).toEqual({ kind: 'fact', person_ids: [2] })
    expect(changedParts(lamp, { ...draft, persons: [bo, ana] })).toEqual({})
  })
  it('starts a new one with the open Person filled in', () => {
    expect(partsOf(emptyDraft(ana))).toEqual({ kind: 'gag', name: '', explanation: '', spellings: [], misheard: [], person_ids: [1] })
    expect(partsOf(emptyDraft(undefined)).person_ids).toEqual([])
  })
  it('says what is missing', () => {
    const draft = draftOf(lamp)
    expect(problem(draft)).toBeNull()
    expect(problem({ ...draft, name: ' ' })).toBe('Needs a name.')
    expect(problem({ ...draft, explanation: ' ' })).toBe('Needs an explanation.')
    const word = { ...draft, kind: 'word', explanation: '' }
    expect(problem(word)).toBeNull()
    expect(problem({ ...word, spellings: [] })).toBe('Needs an explanation or a spelling.')
  })
})

describe('what an entry rests on', () => {
  const clip = (id, isNew = false) => ({ video_id: id, new: isNew })
  const on = (id, night) => ({ ...clip(id), night })
  it('counts the Gaming nights of its clips', () => {
    const text = (...clips) => evidenceText(entry('a', 'gag', [], { clips }))
    expect(text(on('v', '2026-05-01'), on('w', '2026-05-01'), on('x', '2026-05-09'))).toBe('3 clips, 2 nights')
    expect(text(on('v', '2026-05-01'))).toBe('1 clip, 1 night')
    expect(text(on('v', '2026-05-01'), on('w', null))).toBe('2 clips, 1 night')
    expect(text(on('v', null))).toBe('1 clip')
  })
  it('in one line', () => {
    expect(evidenceText(entry('a', 'gag', [], { clips: [clip('v')] }))).toBe('1 clip')
    expect(evidenceText(entry('a', 'gag', [], { clips: [clip('v'), clip('w')] }))).toBe('2 clips')
    expect(evidenceText(entry('a', 'gag', [], { words: [{ text: 't' }] }))).toBe('No clip, a human wrote it')
    expect(evidenceText(entry('a', 'gag'))).toBe('No clips')
  })
  it('names the clips no admin has looked at', () => {
    expect(newClipIds(entry('a', 'gag', [], { clips: [clip('v', true), clip('w'), clip('x', true)] }))).toEqual(['v', 'x'])
  })
  it('says where a human\'s words are from, as far as it is known', () => {
    const at = '2026-05-01T12:00:00+00:00'
    expect(wordsOrigin({ origin: 'review_note', compilation: 'reel-7', written_at: at })).toBe('Written by a human in a review note for reel-7, May 1, 2026')
    expect(wordsOrigin({ origin: 'brief', compilation: null, written_at: null })).toBe('Written by a human in a brief')
  })
  it('says who changed it last, when, and how it began', () => {
    const last = { at: '2026-05-01T12:00:00+00:00', by: { username: 'ana', display_name: 'Ana', name: 'Ana' } }
    expect(originText({ began: 'hand', last_change: last })).toBe('Written by hand. Last changed by Ana, May 1, 2026.')
    expect(originText({ began: 'suggestion', last_change: { ...last, by: null } })).toBe(
      'Began as a suggestion. Last changed by a deleted account, May 1, 2026.')
  })
})

describe('the times of a citation', () => {
  const speech = (time) => ({ time, source: 'speech' })
  it('show as minutes, a title without one as what it is', () => {
    expect(citationLabel(speech(75.4))).toBe('1:15')
    expect(citationLabel({ time: null, source: 'title' })).toBe('title')
    expect(citationLabel({ time: null, source: 'summary' })).toBe('summary')
  })
  it('play from 1.5 s before the quote, in the time of the trimmed file', () => {
    expect(playFrom(speech(10), null)).toBe(8.5)
    expect(playFrom(speech(1), null)).toBe(0)
    expect(playFrom(speech(null), null)).toBe(0)
    expect(playFrom(speech(25), { start: 10, end: 40 })).toBe(13.5)
    expect(playFrom(speech(10.5), { start: 10, end: 40 })).toBe(0)
  })
  it('don\'t play when the quote was trimmed off', () => {
    expect(playFrom(speech(5), { start: 10, end: 40 })).toBeNull()
    expect(playFrom(speech(50), { start: 10, end: 40 })).toBeNull()
  })
  it('lead to the clip\'s page at the same second', () => {
    expect(watchPath('v1', speech(25), { start: 10, end: 40 })).toBe('/watch/v1?t=13.5')
    expect(watchPath('v1', speech(null), null)).toBe('/watch/v1')
    expect(watchPath('v1', speech(5), { start: 10, end: 40 })).toBe('/watch/v1')
  })
})

it('a link opens one entry', () => {
  expect(entryPath('ab12')).toBe('/settings?tab=lore&entry=ab12')
})

it("a human's words play the clip they are about from its start", () => {
  const clip = { video_id: 'v1', title: 'At the lake', trim: { start: 5, end: null } }
  const cue = cueOfWords({ text: 'She means the lake.', video_id: 'v1', clip })
  expect(cue).toEqual({ clip, citation: { time: null, quote: 'She means the lake.', source: null } })
  expect(playFrom(cue.citation, clip.trim)).toBe(0)
  expect(cueOfWords({ text: 'So we say.', video_id: null, clip: null })).toBe(null)
})

describe('an entry that two admins edit', () => {
  const read = entry('lamp', 'gag', [ana], { explanation: 'As read.', spellings: ['lamp'], version: 'v1' })
  const now = (more) => ({ ...read, version: 'v2', ...more })
  const typed = (change, edit = newEdit(read)) => ({ ...edit, draft: { ...edit.draft, ...change } })

  it('is left alone while it did not change', () => {
    const edit = typed({ name: 'Mine' })
    expect(editOn({ ...read, clips: [{}] }, edit)).toBe(edit)
  })
  it('keeps edits of different parts both, and saves only the own ones', () => {
    const theirs = now({ explanation: 'Theirs.', persons: [ana, bo] })
    const edit = editOn(theirs, typed({ name: 'Mine' }))
    expect(edit).toMatchObject({ base: theirs, newer: [], draft: { name: 'Mine', explanation: 'Theirs.', persons: [ana, bo] } })
    expect(changedParts(edit.base, edit.draft)).toEqual({ name: 'Mine' })
  })
  it('keeps the own text of a part both edited, and says that there is a newer one', () => {
    const edit = editOn(now({ explanation: 'Theirs.' }), typed({ explanation: 'Mine.', name: 'Mine' }))
    expect(edit).toMatchObject({ newer: ['explanation'], draft: { explanation: 'Mine.' } })
    // also when yet another part is edited then
    expect(editOn(now({ version: 'v3', explanation: 'Theirs.', spellings: [] }), edit)).toMatchObject({ newer: ['explanation'], draft: { spellings: [] } })
  })
  it('has nothing to choose when both wrote the same', () => {
    expect(editOn(now({ explanation: 'Same.', persons: [bo, ana] }), typed({ explanation: 'Same.', persons: [ana, bo] })).newer).toEqual([])
  })
})
