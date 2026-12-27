import { describe, expect, it } from 'vitest'
import {
  acceptLabel, batchOf, blockedBy, cardFor, judgementLabel, judgementOf, messageAfter, messageOf, newCard, notUsedMessage, pickText, suggestedDraft, strikeClip, toggleEdit, undoMessageOf, undoOf,
} from './judging'
import { readSuggestion } from './suggestionModel'

const ana = { id: 1, name: 'Ana' }
const bo = { id: 2, name: 'Bo' }
const persons = [ana, bo]
const lamp = { id: 'e1', kind: 'gag', name: 'The lamp', explanation: 'By hand.', spellings: ['lamp'], misheard: [], persons: [ana], clips: [], words: [] }
const raw = (id, more = {}) => ({
  id, version: `v-${id}`, type: 'new', state: 'waiting', entry: null, same_as: null, old: {}, now: {}, choose: [], reason: 'r', differs_from: [],
  parts: { kind: 'fact', name: id, explanation: 'x', spellings: [], misheard: [], person_ids: [2] },
  clips: [], nights: 0, words: [], came_back: null, judged: null, ...more,
})
const read = (s, entry = lamp) => readSuggestion(s, [entry], persons)
const tall = read(raw('Tall'))
const ref = { id: 'e1', kind: 'gag', name: 'The lamp', deleted: false }
// The agent read "As read.", an admin made it "By hand." since.
const clash = read(raw('c', {
  type: 'change', entry: ref, parts: { explanation: 'Suggested.', spellings: ['lamp', 'lamps'] },
  old: { explanation: 'As read.', spellings: ['lamp'] }, now: { explanation: 'By hand.', spellings: ['lamp'] }, choose: ['explanation'],
}))
const removal = read(raw('r', { type: 'removal', entry: ref, parts: {} }))
const edited = (s, change, card = newCard(s)) => {
  const open = toggleEdit(s, card)
  return { ...open, draft: { ...open.draft, ...change } }
}

describe('a judgement', () => {
  it('names the version that was seen', () => {
    for (const verdict of ['not_yet', 'never', 'accept'])
      expect(judgementOf(tall, verdict, newCard(tall))).toEqual({ id: 'Tall', version: 'v-Tall', verdict })
  })
  it('accepts with the parts that were edited, and without the clips struck out', () => {
    const card = strikeClip(edited(tall, { explanation: 'y', persons: [ana] }), 'v1')
    expect(judgementOf(tall, 'accept', card)).toEqual({
      id: 'Tall', version: 'v-Tall', verdict: 'accept', parts: { explanation: 'y', person_ids: [1] }, without_clips: ['v1'],
    })
    expect(judgementOf(tall, 'never', card)).toEqual({ id: 'Tall', version: 'v-Tall', verdict: 'never' })
  })
  it('of an opened but unchanged form is a plain accept', () => {
    expect(judgementOf(tall, 'accept', toggleEdit(tall, newCard(tall)))).toEqual({ id: 'Tall', version: 'v-Tall', verdict: 'accept' })
  })
  it('leaves out a Person who is gone by now', () => {
    const s = read(raw('Tall', { parts: { ...raw('Tall').parts, person_ids: [2, 77] } }))
    expect(judgementOf(s, 'accept', newCard(s)).parts).toEqual({ person_ids: [2] })
  })
  it('says which of two texts was picked', () => {
    expect(judgementOf(clash, 'accept', pickText(clash, newCard(clash), 'explanation', 'now')).choose).toEqual({ explanation: 'now' })
  })
  it('of an edited change has every part it changes, as the form shows it', () => {
    const card = edited(clash, { name: 'Lamps' }, pickText(clash, newCard(clash), 'explanation', 'now'))
    expect(judgementOf(clash, 'accept', card)).toEqual({
      id: 'c', version: 'v-c', verdict: 'accept', parts: { name: 'Lamps', explanation: 'By hand.', spellings: ['lamp', 'lamps'] },
    })
  })
})

describe('the form for a suggestion', () => {
  it('starts with the entry as it would be', () => {
    expect(suggestedDraft(tall, {})).toEqual({ kind: 'fact', name: 'Tall', explanation: 'x', spellings: [], misheard: [], persons: [bo] })
    expect(suggestedDraft(clash, {})).toMatchObject({ name: 'The lamp', explanation: 'Suggested.', spellings: ['lamp', 'lamps'], persons: [ana] })
    expect(suggestedDraft(clash, { explanation: 'now' }).explanation).toBe('By hand.')
  })
  it('follows a text picked while it is open', () => {
    const card = pickText(clash, toggleEdit(clash, newCard(clash)), 'explanation', 'now')
    expect(card.draft.explanation).toBe('By hand.')
    expect(pickText(clash, card, 'explanation', 'suggested').draft.explanation).toBe('Suggested.')
  })
  it('drops the edits when it is closed', () => {
    const card = strikeClip(edited(tall, { name: 'Other' }), 'v1')
    expect(toggleEdit(tall, card)).toMatchObject({ draft: null, without: [] })
  })
  it('puts a struck clip back', () => {
    expect(strikeClip(strikeClip(newCard(tall), 'v1'), 'v1').without).toEqual([])
  })
})

describe('what is in the way of accepting', () => {
  const PICK = 'Pick one of the two texts first.'
  it('is a text nobody picked', () => {
    expect(blockedBy(clash, newCard(clash))).toBe(PICK)
    expect(blockedBy(clash, toggleEdit(clash, newCard(clash)))).toBe(PICK)
    expect(blockedBy(clash, pickText(clash, newCard(clash), 'explanation', 'suggested'))).toBeNull()
  })
  it('is not, when the admin wrote a third one', () => {
    expect(blockedBy(clash, edited(clash, { explanation: 'Both.' }))).toBeNull()
  })
  it('is a form that is not complete', () => {
    expect(blockedBy(tall, edited(tall, { explanation: '' }))).toBe('Needs an explanation.')
  })
  it('is nothing else', () => {
    expect(blockedBy(tall, newCard(tall))).toBeNull()
    expect(blockedBy(removal, newCard(removal))).toBeNull()
  })
  it('the button says what accepting does', () => {
    expect([acceptLabel(tall, newCard(tall)), acceptLabel(tall, toggleEdit(tall, newCard(tall))), acceptLabel(clash, newCard(clash)), acceptLabel(removal, newCard(removal))])
      .toEqual(['Accept', 'Accept with edits', 'Accept change', 'Remove the entry'])
  })
})

describe('a suggestion that changes while it is open', () => {
  const newer = read(raw('Tall', { version: 'v2', parts: { ...raw('Tall').parts, name: 'Very tall', explanation: 'x, and more' } }))

  it('says that the agent added to it', () => {
    const card = cardFor(newer, newCard(tall))
    expect(card.notice).toEqual({ text: 'The agent added to this suggestion while you had it open. This is the new version.', parts: [] })
    expect(judgementOf(newer, 'accept', card).version).toBe('v2')
  })
  it('keeps the edits, and shows the new text of a part that was edited', () => {
    const card = cardFor(newer, edited(tall, { explanation: 'mine' }))
    expect(card.draft).toMatchObject({ name: 'Very tall', explanation: 'mine' })
    expect(card.notice.parts).toEqual(['explanation'])
  })
  it('says when it was the entry that changed, and asks again for a text', () => {
    const picked = pickText(clash, newCard(clash), 'explanation', 'now')
    const after = read({ ...clash, version: 'v2', now: { ...clash.now, explanation: 'By hand, twice.' } }, { ...lamp, explanation: 'By hand, twice.' })
    const card = cardFor(after, picked)
    expect(card.notice.text).toBe('Its entry was edited while you had this open. This is how it looks now.')
    expect(blockedBy(after, card)).toBe('Pick one of the two texts first.')
  })
  it('says nothing when the admin edited the entry, unless that hides an edit of the suggestion', () => {
    const entry = { ...lamp, explanation: 'By hand, twice.' }
    const after = read({ ...clash, version: 'v2', now: { ...clash.now, explanation: 'By hand, twice.' } }, entry)
    expect(cardFor(after, newCard(clash), true)).toMatchObject({ seen: after, notice: null })
    const change = (parts, now) => read(raw('d', { type: 'change', entry: ref, version: `v-${now}`, parts, old: { explanation: 'By hand.' }, now: { explanation: now } }), { ...lamp, name: now })
    const [before, later] = [change({ explanation: 'x' }, 'By hand.'), change({ explanation: 'x' }, 'Renamed')]
    expect(cardFor(later, edited(before, { name: 'mine' }), true).notice.parts).toEqual(['name'])
    expect(cardFor({ ...after, reason: 'Better.' }, newCard(clash), true).notice.text).toMatch(/^The agent added/)
  })
  it('keeps a text that was picked and is still one of the two', () => {
    const picked = pickText(clash, newCard(clash), 'explanation', 'now')
    expect(blockedBy({ ...clash, version: 'v2', reason: 'Better.' }, cardFor({ ...clash, version: 'v2', reason: 'Better.' }, picked))).toBeNull()
  })
  it('forgets struck clips that are gone', () => {
    const clip = (id) => ({ video_id: id, citations: [] })
    const before = { ...tall, clips: [clip('a'), clip('b')] }
    const card = strikeClip(strikeClip(toggleEdit(before, newCard(before)), 'a'), 'b')
    expect(cardFor({ ...before, version: 'v2', clips: [clip('b')] }, card).without).toEqual(['b'])
  })
  it('is left alone while nothing changed, and starts empty', () => {
    const card = edited(tall, { name: 'Other' })
    expect(cardFor(tall, card)).toBe(card)
    expect(cardFor(tall, undefined)).toEqual(newCard(tall))
  })
})

describe('several at once', () => {
  it('leave out a change with two texts, when they are accepted', () => {
    expect(batchOf([tall, clash, removal], 'accept')).toEqual({ judged: [tall, removal], left: [clash] })
    expect(batchOf([tall, clash], 'never')).toEqual({ judged: [tall, clash], left: [] })
  })
  it('are named by their number, one by its name', () => {
    expect(judgementLabel('accept', [tall])).toBe('Accepted: Tall')
    expect(judgementLabel('not_yet', [tall, clash])).toBe('Not yet: 2 suggestions')
    expect(judgementLabel('take_back', [tall])).toBe('Taken back: Tall')
  })
})

describe('what a judgement came to', () => {
  const boss = { username: 'boss', display_name: 'Boss', name: 'Boss', avatar_url: null }
  const ok = (s) => ({ id: s.id, ok: true, suggestion: { ...s, state: 'accepted', version: `${s.version}+` } })
  const taken = { id: 'Tall', ok: false, code: 'judged', error: 'e', suggestion: { ...tall, state: 'never', judged: { at: '2026-12-02T12:00:00+00:00', by: boss, edited: false } } }
  const newer = { id: 'c', ok: false, code: 'outdated', error: 'e', suggestion: { ...clash, version: 'v2' } }

  it('needs no words when all went well', () => {
    expect(messageOf([tall, removal], [ok(tall), ok(removal)])).toBeNull()
  })
  it('says what became of one that somebody else judged first', () => {
    expect(messageOf([tall], [taken])).toBe('Boss dismissed "Tall" as "never" on Dec 2, 2026. Your verdict was not used.')
  })
  it('says that a dismissed one changed meanwhile: it is not open anywhere', () => {
    const dismissed = read(raw('Tall', { state: 'never', judged: { at: '2026-05-01T10:00:00Z', by: null, edited: false } }))
    expect(messageOf([dismissed], [{ id: 'Tall', ok: false, code: 'outdated', error: 'x', suggestion: dismissed }])).toBe('"Tall" changed meanwhile: look at it again.')
  })
  it('says nothing of one that changed and is open: the page shows its new version', () => {
    expect(messageOf([clash], [newer])).toBeNull()
  })
  it('but says so once the admin has moved on', () => {
    expect(messageOf([clash], [newer], [], false)).toBe('"The lamp" changed meanwhile: look at it again.')
  })
  it('of several counts the good ones, and names the others', () => {
    expect(messageOf([tall, clash, removal], [taken, newer, ok(removal)], [])).toBe(
      '1 of 3 done. Boss dismissed "Tall" as "never" on Dec 2, 2026. Your verdict was not used. "The lamp" changed meanwhile: look at it again.')
    expect(messageOf([tall], [ok(tall)], [clash])).toBe('1 of 2 done. "The lamp" has two texts to choose from: judge it alone.')
  })
  it('gives the server\'s reason for the rest', () => {
    expect(messageOf([tall], [{ id: 'Tall', ok: false, code: 'form', error: 'Needs a name.', suggestion: tall }])).toBe('"Tall": Needs a name.')
  })
})

describe('undo', () => {
  it('takes back what was judged, the last one first', () => {
    const results = [
      { id: 'a', ok: true, suggestion: { id: 'a', version: 'va' } },
      { id: 'b', ok: false, code: 'judged', suggestion: { id: 'b', version: 'vb' } },
      { id: 'c', ok: true, suggestion: { id: 'c', version: 'vc' } },
    ]
    expect(undoOf(results)).toEqual([{ id: 'c', version: 'vc', verdict: 'undo' }, { id: 'a', version: 'va', verdict: 'undo' }])
  })
})

describe('what undoing came to', () => {
  const names = new Map([['a', 'Tall'], ['b', 'The lamp']])
  it('needs no words when it worked', () => {
    expect(undoMessageOf(names, [{ id: 'a', ok: true }])).toBeNull()
  })
  it('names what could not be undone, and why', () => {
    const boss = { username: 'boss', display_name: 'Boss', name: 'Boss', avatar_url: null }
    const judged = { at: '2026-12-02T12:00:00+00:00', by: boss, edited: false }
    expect(undoMessageOf(names, [
      { id: 'b', ok: false, code: 'entry_changed', error: 'Boss edited the entry since.' },
      { id: 'a', ok: false, code: 'judged', error: 'e', suggestion: { ...tall, state: 'never', judged } },
    ])).toBe('Could not undo "The lamp": Boss edited the entry since. Could not undo "Tall": Boss dismissed "Tall" as "never" on Dec 2, 2026.')
    expect(undoMessageOf(new Map([['e1', 'The lamp']]), [{ entry_id: 'e1', ok: false, code: 'not_deleted', error: 'It is there.' }])).toBe(
      'Could not undo "The lamp": It is there.')
  })
})

describe('the message while several things are stored one after the other', () => {
  const first = { text: 'first', at: 10000 }
  const second = { text: 'second', at: 20000 }
  it('goes once the next thing went well', () => {
    expect(messageAfter(null, 5000, null)).toBeNull()
    expect(messageAfter(first, 15000, null)).toBeNull()
    expect(messageAfter(first, 15000, second)).toBe(second)
  })
  it('stays when that was asked for before it could be read', () => {
    expect(messageAfter(first, 9000, null)).toBe(first)
    expect(messageAfter(first, 10500, null)).toBe(first)
    expect(messageAfter({ ...first, waitingId: 'w' }, 10500, second)).toEqual({ text: 'first second', waitingId: 'w', at: 20000 })
  })
  it('says of a key that came too early that it did nothing', () => {
    expect(notUsedMessage('Never: Tall')).toBe('Your last key or click was not used: "Never: Tall" was still being saved.')
  })
})
