// Where the volume desk goes, and in which form. Pure functions of the rectangles in the window:
// `button` the volume button, `player` around it, `view` the window, `desk` the desk's own size.

const GAP = 10 // px between the button and the desk
const EDGE = 8 // px that stay free around the desk
// px above the button; with less, upright faders would get too short to set. The desk then has one row per
// fader, and is higher than that room: it lies beside the button, over the rest of the control bar.
const ROOM_FOR_COLUMNS = 190
const ROWS_WIDTH = 280
const NARROWEST_ROWS = 200

export const roomAbove = (button) => button.top - GAP - EDGE
export const needsRows = (button) => roomAbove(button) < ROOM_FOR_COLUMNS

const leftmost = (player) => Math.max(player.left, 0) + EDGE

/** How wide a desk with rows is. Where nothing useful fits beside the button, it covers the button. */
export const rowsWidth = ({ button, player }) => {
  const beside = button.left - GAP - leftmost(player)
  return Math.min(ROWS_WIDTH, beside >= NARROWEST_ROWS ? beside : player.right - EDGE - leftmost(player))
}

/** {left, bottom} in px: inside the player's sides and never above the window. */
export const deskPosition = ({ button, player, view, desk }) => {
  const wanted = needsRows(button) ? button.left - GAP - desk.width : button.left + button.width / 2 - desk.width / 2
  const rightmost = Math.min(player.right, view.width) - EDGE - desk.width
  return {
    left: Math.max(leftmost(player), Math.min(rightmost, wanted)),
    bottom: Math.min(view.height - button.top + GAP, view.height - EDGE - desk.height),
  }
}
