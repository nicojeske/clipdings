import { describe, expect, it } from 'vitest'
import { deskPosition, needsRows, roomAbove, rowsWidth } from './deskPlace'

// The volume button of a player that starts at the window's top left corner.
const at = (left, top) => ({ left, top, width: 34 })
const box = (position, desk, view) => ({ ...position, right: position.left + desk.width, top: view.height - position.bottom - desk.height })

describe('where the volume desk goes', () => {
  it('stands above the button, inside the player', () => {
    const desk = { width: 270, height: 216 }, view = { width: 1280, height: 900 }, player = { left: 100, right: 1000 }
    expect(needsRows(at(500, 600))).toBe(false)
    expect(box(deskPosition({ button: at(500, 600), player, view, desk }), desk, view)).toMatchObject({ left: 382, top: 374 })
    expect(box(deskPosition({ button: at(940, 600), player, view, desk }), desk, view)).toMatchObject({ right: 992, top: 374 })
    expect(box(deskPosition({ button: at(110, 600), player, view, desk }), desk, view)).toMatchObject({ left: 108, top: 374 })
  })

  it.each([
    ['a phone on its side', at(556, 98), { width: 640, height: 300 }, { left: 57, right: 640 }],
    ['the pop-up player on an upright phone', at(280, 160), { width: 360, height: 740 }, { left: 0, right: 360 }],
    ['the narrowest phone', at(240, 140), { width: 320, height: 568 }, { left: 0, right: 320 }],
  ])('lies beside the button when there is little room above it: %s', (_, button, view, player) => {
    expect(needsRows(button)).toBe(true)
    const desk = { width: rowsWidth({ button, player }), height: 164 }
    expect(desk.width).toBeGreaterThanOrEqual(220)
    const { left, right, top } = box(deskPosition({ button, player, view, desk }), desk, view)
    expect(right).toBeLessThan(button.left) // the button can still be tapped
    expect(left).toBeGreaterThanOrEqual(player.left)
    expect(top).toBeGreaterThanOrEqual(8)
    expect(top + desk.height).toBeLessThanOrEqual(view.height - 8)
  })

  it('covers a button too far to the left to lie beside', () => {
    const button = at(102, 140), player = { left: 0, right: 320 }, view = { width: 320, height: 568 }
    const desk = { width: rowsWidth({ button, player }), height: 164 }
    expect(desk.width).toBe(280)
    expect(box(deskPosition({ button, player, view, desk }), desk, view)).toMatchObject({ left: 8, top: 8 })
  })

  it('has as much room as there is above the button', () => {
    expect(roomAbove(at(500, 200))).toBe(182)
  })
})
