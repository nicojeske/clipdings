import { expect, it } from 'vitest'
import { detailsWithoutTrim, withTrimDetails } from './trimDetails'

const trimmed = { video_id: 'a', title: 'A', track_files: true, info: { title: 'A', start_time: 2, end_time: 5, has_crop: true } }

it('takes over what the server says about the trim, for this video only', () => {
  const details = { video_id: 'a', track_files: false, view_count: 3, info: { start_time: 1, has_crop: false } }
  expect(withTrimDetails(trimmed, details)).toEqual({
    video_id: 'a', title: 'A', track_files: false, info: { title: 'A', start_time: 1, end_time: 5, has_crop: false },
  })
  expect(withTrimDetails(trimmed, { ...details, video_id: 'b' })).toBe(trimmed)
  expect(withTrimDetails(null, details)).toBeNull()
})

it('has the details once the trim is removed', async () => {
  const data = { video_id: 'a', track_files: true, info: {} }
  expect(await detailsWithoutTrim('a', async () => ({ data }))).toBe(data)
})

it('still shows the video without its trim when the details cannot be read again', async () => {
  const details = await detailsWithoutTrim('a', () => Promise.reject(new Error('offline')))
  expect(withTrimDetails(trimmed, details)).toEqual({
    video_id: 'a', title: 'A', track_files: false, info: { title: 'A', start_time: null, end_time: null, has_crop: false },
  })
})
