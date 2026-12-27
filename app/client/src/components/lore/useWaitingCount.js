import React from 'react'
import { GroupLoreService } from '../../services'
import { createWaitingCount } from './waitingCount'

export const waitingCount = createWaitingCount(async () => (await GroupLoreService.waiting()).data.waiting)

const EVERY = 60_000 // ms; an agent sends once a day, but the page may stay open

// The number of waiting suggestions, null while unknown. Pass false where the account is no admin:
// then nothing is asked.
export const useWaitingCount = (isAdmin) => {
  const n = React.useSyncExternalStore(waitingCount.subscribe, waitingCount.get)
  React.useEffect(() => {
    if (!isAdmin) return undefined
    const refresh = () => document.visibilityState === 'visible' && waitingCount.refresh()
    refresh()
    const timer = setInterval(refresh, EVERY)
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', refresh)
    return () => {
      clearInterval(timer)
      window.removeEventListener('focus', refresh)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [isAdmin])
  return isAdmin ? n : null
}
