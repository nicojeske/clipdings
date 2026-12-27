import { describe, expect, it, vi } from 'vitest'
import { handleKey } from './loreKeys'

// Stand-ins for the document's elements.
const el = (tagName, more = {}) => ({ tagName, isContentEditable: false, closest: () => null, ...more })
const body = el('BODY')
const doc = (activeElement, modals = []) => ({ activeElement, querySelectorAll: () => modals })
const press = (key, { target = body, active = target, modals, ...more } = {}) => {
  const event = { key, target, preventDefault: vi.fn(), ...more }
  const keys = { a: vi.fn(), j: vi.fn(), digit: vi.fn() }
  handleKey(event, keys, doc(active, modals))
  return { ...keys, event }
}

describe('a key', () => {
  it('does what it stands for, with caps lock too', () => {
    const { a, event } = press('a')
    expect(a).toHaveBeenCalledOnce()
    expect(event.preventDefault).toHaveBeenCalled()
    expect(press('A').a).toHaveBeenCalledOnce()
  })
  it('from 1 to 9 is a quote', () => {
    expect(press('3').digit).toHaveBeenCalledWith(3)
    expect(press('0').digit).not.toHaveBeenCalled()
  })
  it('that stands for nothing is left alone', () => {
    expect(press('q').event.preventDefault).not.toHaveBeenCalled()
    expect(press('constructor').event.preventDefault).not.toHaveBeenCalled()
  })
  it('does nothing while text is typed', () => {
    const field = el('TEXTAREA')
    expect(press('a', { target: field }).a).not.toHaveBeenCalled()
    expect(press('1', { target: field }).digit).not.toHaveBeenCalled()
    // A letter typed on a chip of a field goes to the field, which has focus by then.
    expect(press('a', { target: body, active: el('INPUT', { type: 'text' }) }).a).not.toHaveBeenCalled()
  })
  it('works on a ticked checkbox and a button', () => {
    expect(press('a', { target: el('INPUT', { type: 'checkbox' }) }).a).toHaveBeenCalledOnce()
    expect(press('a', { target: el('BUTTON') }).a).toHaveBeenCalledOnce()
  })
  it('does nothing with Ctrl, Alt or Meta, or under a dialog', () => {
    for (const mod of ['ctrlKey', 'altKey', 'metaKey']) expect(press('a', { [mod]: true }).a).not.toHaveBeenCalled()
    expect(press('a', { modals: [el('DIV')] }).a).not.toHaveBeenCalled()
  })
  it('held down moves on, but judges once', () => {
    expect(press('a', { repeat: true }).a).not.toHaveBeenCalled()
    expect(press('j', { repeat: true }).j).toHaveBeenCalledOnce()
  })
})
