import { describe, expect, it } from 'vitest'
import {
  bringsFact, fateOf, gistOf, inboxGroups, isDismissed, isWaiting, kindCounts, landing, neighbour, openParts, partText, readSuggestion, restsOn, suggestionPath, typeOf,
} from './suggestionModel'

const ana = { id: 1, name: 'Ana' }
const bo = { id: 2, name: 'Bo' }
const persons = [ana, bo]
const lamp = {
  id: 'e1', kind: 'gag', name: 'The lamp', explanation: 'Somebody hits it.', spellings: ['lamp'], misheard: [], persons: [ana], clips: [], words: [],
}
const boss = { username: 'boss', display_name: 'Boss', name: 'Boss', avatar_url: null }
const raw = (id, more = {}) => ({
  id, version: `v-${id}`, type: 'new', state: 'waiting', entry: null, same_as: null, old: {}, now: {}, choose: [], reason: 'r', differs_from: [],
  parts: { kind: 'fact', name: id, explanation: 'x', spellings: [], misheard: [], person_ids: [2] },
  clips: [], nights: 0, words: [], came_back: null, judged: null, ...more,
})
const change = (parts, more = {}) => raw('c', { type: 'change', entry: { id: 'e1', kind: 'gag', name: 'The lamp', deleted: false }, parts, old: {}, now: {}, ...more })
const read = (s) => readSuggestion(s, [lamp], persons)

describe('reading a suggestion', () => {
  it('gives a new one the parts it proposes, with its Persons', () => {
    expect(read(raw('Tall'))).toMatchObject({ kind: 'fact', name: 'Tall', explanation: 'x', persons: [bo], current: null })
  })
  it('lays the parts of a change over its entry', () => {
    expect(read(change({ explanation: 'Bo hits it.' }))).toMatchObject({
      kind: 'gag', name: 'The lamp', explanation: 'Bo hits it.', spellings: ['lamp'], persons: [ana], current: lamp,
    })
    expect(read(change({ name: 'The lamps', person_ids: [1, 2] }))).toMatchObject({ name: 'The lamps', persons: [ana, bo] })
  })
  it('gives a removal the text of its entry', () => {
    expect(read(change({}, { type: 'removal' }))).toMatchObject({ name: 'The lamp', explanation: 'Somebody hits it.', persons: [ana] })
  })
  it('knows kind and name of a change whose entry is gone, and leaves out a Person who is', () => {
    const gone = { ...change({ explanation: 'y' }), entry: { id: 'e9', kind: 'word', name: 'Flunk', deleted: true } }
    expect(read(gone)).toMatchObject({ kind: 'word', name: 'Flunk', explanation: 'y', persons: [], current: null })
    expect(read(raw('Tall', { parts: { ...raw('Tall').parts, person_ids: [2, 77] } })).persons).toEqual([bo])
  })
})

describe('the mark of a suggestion', () => {
  it('is its type, or that it came back', () => {
    const back = { came_back: { dismissed_at: '2026-11-01T10:00:00+00:00', dismissed_by: null } }
    expect([raw('a'), change({}), change({}, { type: 'removal' }), raw('b', back), change({}, back)].map((s) => typeOf(s).label)).toEqual([
      'New', 'Change', 'Remove', 'Came back', 'Came back',
    ])
  })
})

describe('what a change still changes', () => {
  it('is what the entry had when the agent read it, and what two texts are for', () => {
    const s = change(
      { explanation: 'new', spellings: ['lamp', 'lamps'], name: 'Lamps' },
      { old: { explanation: 'old', spellings: ['lamp'], name: 'Lamp' }, now: { explanation: 'mine', spellings: ['lamp'], name: 'Lamp' }, choose: ['explanation'] },
    )
    expect(openParts(s)).toEqual(['explanation', 'spellings', 'name'])
  })
  it('leaves out what the entry says already', () => {
    const s = change(
      { explanation: 'new', spellings: ['a', 'b'] },
      { old: { explanation: 'old', spellings: ['a'] }, now: { explanation: 'new', spellings: ['a'] } },
    )
    expect(openParts(s)).toEqual(['spellings'])
  })
  it('does not mind the order of a list', () => {
    expect(openParts(change({ spellings: ['c'] }, { old: { spellings: ['a', 'b'] }, now: { spellings: ['b', 'a'] } }))).toEqual(['spellings'])
  })
})

describe('a part as text', () => {
  it('reads the same in every shape', () => {
    expect(partText('explanation', 'Hits it.', persons)).toBe('Hits it.')
    expect(partText('spellings', ['a', 'b'], persons)).toBe('a, b')
    expect(partText('person_ids', [2, 1], persons)).toBe('Ana, Bo')
    expect(partText('kind', 'gag', persons)).toBe('Gag')
    expect(partText('misheard', [], persons)).toBe('None')
    expect(partText('explanation', '', persons)).toBe('None')
  })
})

describe('the inbox', () => {
  const list = [raw('z', { parts: { ...raw('z').parts, person_ids: [] } }), raw('b1'), change({}), raw('b2', { parts: { ...raw('b2').parts, kind: 'word' } })].map(read)
  const shape = (groups) => groups.map((g) => [g.title, g.suggestions.map((s) => s.id)])

  it('groups by Person in their order, the whole group last', () => {
    expect(shape(inboxGroups(list, persons))).toEqual([['Ana', ['c']], ['Bo', ['b1', 'b2']], ['The whole group', ['z']]])
  })
  it('has one about several Persons once', () => {
    const both = read(raw('both', { parts: { ...raw('both').parts, person_ids: [1, 2] } }))
    expect(shape(inboxGroups([both], persons))).toEqual([['Ana', ['both']]])
  })
  it('can show one kind', () => {
    expect(shape(inboxGroups(list, persons, 'word'))).toEqual([['Bo', ['b2']]])
    expect(kindCounts(list)).toEqual([['fact', 2], ['gag', 1], ['word', 1]])
  })
})

describe('the next one', () => {
  const order = ['a', 'b', 'c', 'd']
  it('is the one after, without those that are gone', () => {
    expect(neighbour(order, 'b', ['a', 'c', 'd'])).toBe('c')
    expect(neighbour(order, 'b', ['a', 'd'])).toBe('d')
  })
  it('is the one before at the end of the list, and none when nothing is left', () => {
    expect(neighbour(order, 'd', ['a', 'b'])).toBe('b')
    expect(neighbour(order, 'd', [])).toBeNull()
  })
})

describe('the states', () => {
  const judged = (state, by = boss) => raw('Tall', { state, judged: { at: '2026-12-02T12:00:00+00:00', by, edited: false } })
  it('are waiting, dismissed and accepted', () => {
    const all = [raw('w'), judged('accepted'), judged('not_yet'), judged('never')]
    expect(all.map(isWaiting)).toEqual([true, false, false, false])
    expect(all.map(isDismissed)).toEqual([false, false, true, true])
  })
  it('say what became of a suggestion', () => {
    expect(fateOf(read(judged('accepted')))).toBe('Boss accepted "Tall" on Dec 2, 2026.')
    expect(fateOf(read(judged('not_yet')))).toBe('Boss dismissed "Tall" as "not yet" on Dec 2, 2026.')
    expect(fateOf(read(judged('never', null)))).toBe('Somebody dismissed "Tall" as "never" on Dec 2, 2026.')
    expect(fateOf(read(raw('Tall')))).toBe('"Tall" waits.')
  })
})

describe('one line about a suggestion', () => {
  it('says what it rests on: for a double entry, the one that stays', () => {
    const same_as = { id: 'e2', kind: 'gag', name: 'The light', deleted: false }
    expect(restsOn(read(change({}, { type: 'removal', same_as })))).toBe('Same as "The light"')
    expect(restsOn(read(raw('Tall', { clips: [{ video_id: 'v', night: '2026-05-01', citations: [] }] })))).toBe('1 clip, 1 night')
  })
  it('is its text, the parts it changes, or why the entry should go', () => {
    expect(gistOf(read(raw('Tall')), persons)).toBe('x')
    expect(gistOf(read(change({ explanation: 'Bo hits it.', spellings: ['a', 'b'] })), persons)).toBe('Explanation: Bo hits it. Spellings: a, b')
    expect(gistOf(read(change({}, { type: 'removal', reason: 'Not true.' })), persons)).toBe('Not true.')
  })
})

describe('a link to the page', () => {
  const by = { at: '2026-12-02T12:00:00+00:00', by: boss, edited: false }
  const lore = {
    entries: [lamp],
    suggestions: [raw('w'), raw('n', { state: 'never', judged: by }), change({}, { state: 'accepted', judged: by })].map(read),
  }
  const go = (search, l = lore) => landing(search, l)

  it('opens a waiting suggestion', () => {
    expect(suggestionPath('w')).toBe('/settings?tab=lore&view=suggestions&suggestion=w')
    expect(go('?tab=lore&view=suggestions&suggestion=w')).toEqual({ view: 'suggestions', suggestion: 'w' })
    expect(go('?tab=lore&suggestion=w')).toEqual({ view: 'suggestions', suggestion: 'w' })
  })
  it('says what became of one that was judged, and shows it where it is now', () => {
    expect(go('?suggestion=n')).toEqual({ view: 'dismissed', suggestion: 'n', message: 'Boss dismissed "n" as "never" on Dec 2, 2026.' })
    expect(go('?suggestion=c')).toEqual({ view: 'lore', entry: lamp, message: 'Boss accepted "The lamp" on Dec 2, 2026.' })
  })
  it('says so when there is none', () => {
    expect(go('?suggestion=q')).toEqual({ view: 'suggestions', message: 'The linked suggestion isn\'t there any more.' })
    expect(go('?entry=q')).toEqual({ view: 'lore', message: 'The linked entry doesn\'t exist any more.' })
  })
  it('opens an entry or a view', () => {
    expect(go('?entry=e1')).toEqual({ view: 'lore', entry: lamp })
    expect(go('?view=suggestions')).toEqual({ view: 'suggestions' })
    expect(go('?view=dismissed')).toEqual({ view: 'dismissed' })
  })
  it('without any of it opens what waits, else the lore', () => {
    expect(go('?tab=lore')).toEqual({ view: 'suggestions' })
    expect(go('?view=nonsense', { ...lore, suggestions: [] })).toEqual({ view: 'lore' })
  })
})

it('warns of a fact only where accepting brings one', () => {
  const s = (kind, type = 'new') => ({ kind, type })
  expect(bringsFact([s('gag'), s('fact')])).toBe(true)
  expect(bringsFact([s('word'), s('fact', 'change')])).toBe(true)
  expect(bringsFact([s('gag'), s('fact', 'removal')])).toBe(false)
  expect(bringsFact([])).toBe(false)
})
