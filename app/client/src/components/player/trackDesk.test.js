import { describe, expect, it } from 'vitest'
import {
  deskView,
  loadingFailed,
  moveFader,
  newDesk,
  toggleMute,
  trackGain,
  tracksPlay,
  tracksToLoad,
} from './trackDesk'

const FOUR = [
  { name: 'game', silent: false },
  { name: 'mic', silent: false },
  { name: 'voice', silent: false },
  { name: 'other', silent: false },
]
/** The desk of a one minute Clip that plays at 1x, before any touch. */
const desk = (patch) => ({ ...newDesk({ tracks: FOUR, files: true }), seconds: 60, ...patch })
const percents = (d) => deskView(d).faders.map((f) => f.percent)

describe('before the first touch', () => {
  it('shows the four Tracks at full volume in the order of the file, with no text and no dot', () => {
    const view = deskView(desk())
    expect(view.faders.map((f) => f.name)).toEqual(['Game', 'Mic', 'Voice', 'Other'])
    expect(percents(desk())).toEqual([100, 100, 100, 100])
    expect(view).toMatchObject({ text: null, dot: false })
  })
  it('loads nothing', () => expect(tracksToLoad(desk())).toEqual([]))
})

describe('the first touch', () => {
  it('moves the fader and loads all Tracks', () => {
    const touched = moveFader(desk(), 'game', 30)
    expect(percents(touched)).toEqual([30, 100, 100, 100])
    expect(tracksToLoad(touched)).toEqual(['game', 'mic', 'voice', 'other'])
  })
  it('can be a mute button', () => {
    const muted = toggleMute(desk(), 'mic')
    expect(percents(muted)).toEqual([100, 0, 100, 100])
    expect(tracksToLoad(muted)).toEqual(['game', 'mic', 'voice', 'other'])
  })
})

describe('a mute button', () => {
  it('brings back the volume from before', () => {
    const muted = toggleMute(moveFader(desk(), 'game', 30), 'game')
    expect(deskView(muted).faders[0]).toMatchObject({ percent: 0, muted: true })
    expect(deskView(toggleMute(muted, 'game')).faders[0]).toMatchObject({ percent: 30, muted: false })
  })
  it('is undone by moving the fader', () => {
    expect(percents(moveFader(toggleMute(desk(), 'game'), 'game', 55))[0]).toBe(55)
  })
  it('gives full volume to a Track whose fader was pulled down to nothing', () => {
    const down = moveFader(desk(), 'game', 0)
    expect(deskView(down).faders[0].muted).toBe(true)
    expect(percents(toggleMute(down, 'game'))[0]).toBe(100)
  })
})

describe('the dot on the volume button', () => {
  it('is there while any Track is not at full volume', () => {
    expect(deskView(moveFader(desk(), 'game', 99)).dot).toBe(true)
    expect(deskView(toggleMute(desk(), 'other')).dot).toBe(true)
  })
  it('goes away when all are back at full volume', () => {
    expect(deskView(moveFader(moveFader(desk(), 'game', 20), 'game', 100)).dot).toBe(false)
    expect(deskView(toggleMute(toggleMute(desk(), 'other'), 'other')).dot).toBe(false)
  })
})

describe('how loud a Track plays', () => {
  it('is squared, as in SteamReplay', () => {
    const moved = moveFader(moveFader(desk(), 'game', 50), 'mic', 10)
    expect(['game', 'mic', 'voice'].map((t) => trackGain(moved, t))).toEqual([0.25, expect.closeTo(0.01), 1])
  })
  it('is nothing while muted', () => expect(trackGain(toggleMute(desk(), 'game'), 'game')).toBe(0))
})

// The spec's table of situations, one block per row.
const usable = (d) => deskView(d).faders.map((f) => f.usable)
const ALL = [true, true, true, true]
const NONE = [false, false, false, false]
/** The Game turned down to 30, which is what started the loading. */
const touched = (patch) => ({ ...moveFader(desk(), 'game', 30), ...patch })
const playing = (patch) => touched({ loading: 'done', progress: 1, ...patch })

describe('while the Tracks load', () => {
  it('says so from the first touch on, also while the server still makes the files', () => {
    expect(deskView(touched())).toMatchObject({ text: 'Loading Tracks… 0 %', busy: true })
  })
  it('says how far it is, keeps the faders usable and lets the Mix play', () => {
    const loading = touched({ loading: 'running', progress: 0.404 })
    expect(deskView(loading)).toMatchObject({ text: 'Loading Tracks… 40 %', busy: true, dot: true })
    expect(usable(loading)).toEqual(ALL)
    expect(tracksPlay(loading)).toBe(false)
  })
  it('hands over to the Tracks when they are there', () => {
    expect(tracksPlay(playing())).toBe(true)
    expect(deskView(playing())).toMatchObject({ text: null, busy: false })
    expect(usable(playing())).toEqual(ALL)
  })
})

describe("when the Tracks can't be played", () => {
  it('after a failed load, the desk is grey and at the volumes of the Mix, which plays on', () => {
    const failed = loadingFailed(touched({ loading: 'running', progress: 0.6 }))
    expect(deskView(failed)).toMatchObject({ text: "The Tracks can't be played here.", busy: false, dot: false })
    expect(usable(failed)).toEqual(NONE)
    expect(percents(failed)).toEqual([100, 100, 100, 100])
    expect(tracksPlay(failed)).toBe(false)
    expect(tracksToLoad(failed)).toEqual([])
  })
  it('for want of Track files, the desk says so before any touch and loads nothing', () => {
    const none = desk({ files: false })
    expect(deskView(none).text).toBe("The Tracks can't be played here.")
    expect(usable(none)).toEqual(NONE)
    expect(tracksToLoad(touched({ files: false }))).toEqual([])
  })
  it('stops playing them when the files no longer belong to what plays', () => {
    expect(tracksPlay(playing({ files: false }))).toBe(false)
  })
})

describe('at another speed', () => {
  it.each([0.5, 1.2, 2])('%sx plays the Mix, with the desk grey', (rate) => {
    const fast = playing({ rate })
    expect(deskView(fast).text).toBe('Track volumes work at normal speed only.')
    expect(usable(fast)).toEqual(NONE)
    expect(tracksPlay(fast)).toBe(false)
  })
  it('says so before any touch too', () => {
    expect(deskView(desk({ rate: 2 }))).toMatchObject({ text: 'Track volumes work at normal speed only.', dot: false })
  })
  it('keeps the volumes, which count again at 1x', () => {
    expect(percents(playing({ rate: 2 }))).toEqual([30, 100, 100, 100])
    expect(tracksPlay({ ...playing({ rate: 2 }), rate: 1 })).toBe(true)
  })
})

describe('a long Clip', () => {
  it('has no Track volumes above 5 minutes and loads nothing', () => {
    const long = desk({ seconds: 301 })
    expect(deskView(long).text).toBe('This clip is too long for Track volumes')
    expect(usable(long)).toEqual(NONE)
    expect(tracksToLoad(touched({ seconds: 301 }))).toEqual([])
    expect(tracksPlay(playing({ seconds: 301 }))).toBe(false)
  })
  it('has them as long as the player shows 5:00', () => {
    expect(usable(desk({ seconds: 300.9 }))).toEqual(ALL)
  })
  it('is not loaded before its length is known', () => {
    expect(tracksToLoad(touched({ seconds: null }))).toEqual([])
    expect(deskView(touched({ seconds: null })).text).toBe('Loading Tracks… 0 %')
  })
})

describe('a silent Track', () => {
  const some = (...silent) => ({ tracks: FOUR.map((track, i) => ({ ...track, silent: silent[i] })) })
  it('stays in its place, marked, and cannot be moved', () => {
    const { faders } = deskView(desk(some(false, true, false, true)))
    expect(faders.map((f) => [f.name, f.silent, f.usable])).toEqual([
      ['Game', false, true],
      ['Mic', true, false],
      ['Voice', false, true],
      ['Other', true, false],
    ])
  })
  it('is never loaded', () => {
    expect(tracksToLoad(touched(some(false, true, false, true)))).toEqual(['game', 'voice'])
  })
  it('counts as one with sound while that is not known yet', () => {
    expect(tracksToLoad(touched(some(false, null, true, null)))).toEqual(['game', 'mic', 'other'])
    expect(usable(desk(some(false, null, true, null)))).toEqual([true, true, false, true])
  })
})

describe('several situations at once', () => {
  it('names the one that lasts: no Track files, then too long, then the speed, then the loading', () => {
    const all = { files: false, seconds: 900, rate: 2 }
    expect(deskView(touched(all)).text).toBe("The Tracks can't be played here.")
    expect(deskView(touched({ ...all, files: true })).text).toBe('This clip is too long for Track volumes')
    expect(deskView(touched({ rate: 2 })).text).toBe('Track volumes work at normal speed only.')
  })
})
