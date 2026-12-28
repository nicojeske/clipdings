import { describe, expect, it } from 'vitest'
import { describeSpeaker } from './SpeakerControl'

describe('describeSpeaker', () => {
  it('says who a Speaker is, how sure a suggestion is, or that nobody knows', () => {
    expect(describeSpeaker({ label: 'speaker_1', status: 'confirmed', name: 'Ana' })).toBe('Ana')
    expect(describeSpeaker({ label: 'speaker_1', status: 'suggested', name: 'Ana', score: 0.8 })).toBe('Ana? (80%)')
    expect(describeSpeaker({ label: 'speaker_1', status: 'anonymous' })).toBe('Anonymous')
  })
  it('calls an unnamed Mic "Recorder"', () => {
    expect(describeSpeaker({ label: 'mic', status: 'anonymous' })).toBe('Recorder')
  })
})
