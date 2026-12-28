import { describe, expect, it } from 'vitest'
import { labelNumber, speakerColour } from './speakerStyle'

describe('labelNumber', () => {
  it('reads the trailing number, -1 without one', () => {
    expect(labelNumber('speaker_0')).toBe(0)
    expect(labelNumber('speaker_12')).toBe(12)
    expect(labelNumber('guest')).toBe(-1)
    expect(labelNumber(null)).toBe(-1)
  })
})

describe('speakerColour', () => {
  it('is stable per label and wraps around the palette', () => {
    expect(speakerColour('speaker_1')).toBe(speakerColour('speaker_1'))
    expect(speakerColour('speaker_0')).not.toBe(speakerColour('speaker_1'))
    expect(speakerColour('speaker_9')).toBe(speakerColour('speaker_0'))
    expect(speakerColour('guest')).toBe(speakerColour('speaker_0'))
  })
  it('gives the Mic a colour that no speaker_n, unsure word or new row has', () => {
    const taken = [...Array.from({ length: 30 }, (_, n) => speakerColour(`speaker_${n}`)), '#FFD54F', '#B0BEC5']
    expect(taken).not.toContain(speakerColour('mic'))
  })
})
