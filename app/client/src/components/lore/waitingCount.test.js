import { describe, expect, it, vi } from 'vitest'
import { createWaitingCount } from './waitingCount'

const later = () => {
  let answer
  const promise = new Promise((resolve, reject) => (answer = { resolve, reject }))
  return { promise, ...answer }
}

describe('the number of waiting suggestions', () => {
  it('is unknown until the server answered, then told to all who show it', async () => {
    const count = createWaitingCount(async () => 3)
    const told = vi.fn()
    count.subscribe(told)
    expect(count.get()).toBeNull()
    await count.refresh()
    expect(count.get()).toBe(3)
    expect(told).toHaveBeenCalledOnce()
  })
  it('that a judgement brought is not overwritten by an older question', async () => {
    const asked = later()
    const count = createWaitingCount(() => asked.promise)
    const refreshing = count.refresh()
    count.set(2)
    asked.resolve(3)
    await refreshing
    expect(count.get()).toBe(2)
  })
  it('stays what it was when the server can\'t be reached', async () => {
    const count = createWaitingCount(async () => { throw new Error('offline') })
    count.set(4)
    await count.refresh()
    expect(count.get()).toBe(4)
  })
  it('is told once while it stays the same, and not after leaving', () => {
    const count = createWaitingCount(async () => 0)
    const told = vi.fn()
    const leave = count.subscribe(told)
    count.set(1)
    count.set(1)
    leave()
    count.set(2)
    expect(told).toHaveBeenCalledOnce()
  })
})
