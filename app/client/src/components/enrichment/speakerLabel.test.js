import { describe, expect, it } from 'vitest'
import { fromTracks, labelNumber, unnamedMic } from './speakerLabel'

describe('labelNumber', () => {
  it('reads the trailing number, -1 without one', () => {
    expect(labelNumber('speaker_0')).toBe(0)
    expect(labelNumber('speaker_12')).toBe(12)
    expect(labelNumber('guest')).toBe(-1)
    expect(labelNumber(null)).toBe(-1)
  })
})

it('calls only the Mic the Recorder', () => {
  expect(unnamedMic('mic')).toBe('Recorder')
  expect(unnamedMic('speaker_1')).toBeNull()
})

it('knows a transcript from the Tracks, also without any transcript', () => {
  expect(fromTracks({ made_from: 'tracks' })).toBe(true)
  expect(fromTracks({ made_from: 'mix' })).toBe(false)
  expect(fromTracks({})).toBe(false)
  expect(fromTracks(null)).toBe(false)
})
