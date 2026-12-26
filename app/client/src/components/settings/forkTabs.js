import React from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

// Fork-only Settings tabs that save themselves, so Settings.js shows no Save bar for them.
export const FORK_TABS_WITHOUT_SAVE = new Set(['lore', 'enrichment', 'persons', 'api-tokens'])

// The open Settings tab. A link opens one with /settings?tab=<key>, also while Settings is open;
// choosing another tab drops the link from the address. A tab that isn't in `visibleTabs` can't be linked to.
export const useLinkedTab = (fallback, visibleTabs) => {
  const { search, key: visit } = useLocation()
  const navigate = useNavigate()
  const wanted = new URLSearchParams(search).get('tab')
  const linked = visibleTabs.some((t) => t.key === wanted) ? wanted : null
  const [tab, setTab] = React.useState(linked || fallback)
  React.useEffect(() => {
    if (linked) setTab(linked)
  }, [linked, visit])
  const choose = (key) => {
    setTab(key)
    if (search) navigate('/settings', { replace: true })
  }
  return [tab, choose]
}
