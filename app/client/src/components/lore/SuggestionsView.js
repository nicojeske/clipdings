import React from 'react'
import { Box, Button, Checkbox, Typography } from '@mui/material'
import { checkboxSx } from '../../common/modalStyles'
import { KINDS } from './loreModel'
import { batchOf } from './judging'
import { fateOf, inboxGroups, isWaiting, kindCounts, neighbour, restsOn } from './suggestionModel'
import { Label, faint, plainButton, TypeTag } from './LoreParts'
import { EmptyBox, FactHint } from './SuggestionParts'
import { Panes } from './LoreView'
import SuggestionDetail from './SuggestionDetail'
import { useKeys } from './loreKeys'

const Row = ({ s, open, onOpen, marked, onMark }) => {
  const row = React.useRef(null)
  // Only the list scrolls, never the page: on a phone the open suggestion stands below it.
  React.useEffect(() => {
    if (!open) return
    const list = row.current.closest('[data-list]')
    const [a, b] = [row.current.getBoundingClientRect(), list.getBoundingClientRect()]
    const head = 64 // what sticks to the top of the list
    if (a.top < b.top + head) list.scrollTop -= b.top + head - a.top
    else if (a.bottom > b.bottom) list.scrollTop += a.bottom - b.bottom
  }, [open])
  return (
    <Box ref={row} data-testid="suggestion-row" sx={{ display: 'flex', alignItems: 'center', gap: 0.5, px: 0.5, borderRadius: '8px', bgcolor: open ? '#3399FF26' : 'transparent', '&:hover': { bgcolor: open ? '#3399FF26' : '#FFFFFF0D' } }}>
      <Checkbox size="small" checked={marked} onChange={onMark} inputProps={{ 'aria-label': `Mark ${s.name}` }} sx={checkboxSx} />
      <Box component="button" type="button" onClick={onOpen} aria-current={open ? 'true' : undefined} sx={{ ...plainButton, display: 'flex', alignItems: 'center', gap: 1, flex: 1, minWidth: 0, py: 1, pr: 0.5 }}>
        <Box component="span" sx={{ width: 8, height: 8, borderRadius: '50%', bgcolor: KINDS[s.kind].color, flexShrink: 0 }} />
        <Box component="span" sx={{ flex: 1, minWidth: 0 }}>
          <Typography component="span" noWrap sx={{ display: 'block', fontSize: 14, fontWeight: 600, color: 'white' }}>{s.name}</Typography>
          <Typography component="span" noWrap sx={{ display: 'block', fontSize: 12, color: faint }}>{restsOn(s)}</Typography>
        </Box>
        {(s.type !== 'new' || s.came_back) && <TypeTag s={s} />}
      </Box>
    </Box>
  )
}

const VERDICTS = [['accept', 'Accept'], ['not_yet', 'Not yet'], ['never', 'Never']]

// The inbox: what waits on the left, the open one on the right. `openId` is the caller's, so that
// a link or another view can open one.
const SuggestionsView = ({ lore, judging, openId, setOpenId, onOpen, onOther }) => {
  const waiting = lore.suggestions.filter(isWaiting)
  const [wanted, setKind] = React.useState(null)
  const [marks, setMarks] = React.useState({}) // {id: the version that was marked}
  const kinds = kindCounts(waiting)
  const opened = waiting.find((s) => s.id === openId)
  const kind = kinds.some(([k]) => k === wanted) ? wanted : null // the last of a kind may be judged
  const groups = inboxGroups(waiting, lore.persons, kind)
  const shown = groups.flatMap((g) => g.suggestions)
  const order = shown.map((s) => s.id)

  // Once the open one is judged, here or by somebody else, the next one is open.
  const before = React.useRef([])
  const shownId = React.useRef(null)
  const currentId = order.includes(openId) ? openId : neighbour(before.current, openId, order) || order[0] || null
  const current = shown.find((s) => s.id === currentId)
  React.useEffect(() => {
    const askedFor = openId !== shownId.current
    if (opened && openId !== currentId && askedFor) {
      setKind(null) // the filter hides it
      return
    }
    if (openId !== currentId) {
      if (openId && !opened && !judging.isKnown(openId)) {
        const gone = lore.suggestions.find((s) => s.id === openId)
        judging.say(gone ? fateOf(gone) : 'The suggestion that was open disappeared: its entry says all of it by now or was deleted, or its last clip was.')
      }
      setOpenId(currentId)
    }
    before.current = order
    shownId.current = currentId
  })
  const { open, setFront } = judging
  React.useEffect(() => {
    if (current) open(current)
  }, [current, open])
  React.useEffect(() => {
    setFront(currentId)
    return () => setFront(null)
  }, [currentId, setFront])

  const go = (step) => {
    const next = order[order.indexOf(currentId) + step]
    if (next) setOpenId(next)
  }
  useKeys({ j: () => go(1), k: () => go(-1) })

  const marked = shown.filter((s) => marks[s.id] === s.version)
  const mark = (list, on) => setMarks((all) => ({ ...all, ...Object.fromEntries(list.map((s) => [s.id, on ? s.version : null])) }))
  const judgeMarked = async (verdict) => {
    const { judged, left } = batchOf(marked, verdict)
    const results = await judging.judge(judged, verdict, left)
    if (!results) return
    mark(marked, false) // others may have been marked meanwhile
    const again = results.find((r) => !r.ok && r.suggestion?.state === 'waiting')?.id || left[0]?.id
    if (again) setOpenId(again)
  }

  if (!waiting.length) return <EmptyBox>Nothing waits.</EmptyBox>
  return (
    <Panes
      list={
        <>
          <Box sx={{ position: 'sticky', top: 0, zIndex: 1, bgcolor: 'background.default', pb: 1 }}>
            {marked.length > 0 ? (
              <Box role="group" aria-label="Judge the marked ones" sx={{ display: 'flex', gap: 0.5, alignItems: 'center', bgcolor: '#3399FF1F', borderRadius: '8px', px: 1, py: 0.5, flexWrap: 'wrap' }}>
                <Checkbox
                  size="small" checked={marked.length === shown.length} indeterminate={marked.length < shown.length} onChange={() => mark(shown, marked.length < shown.length)}
                  inputProps={{ 'aria-label': 'Mark all' }} sx={{ ...checkboxSx, ml: -1 }}
                />
                <Typography sx={{ fontSize: 13, flex: 1, whiteSpace: 'nowrap' }}>{marked.length} marked</Typography>
                {VERDICTS.map(([verdict, label]) => (
                  <Button key={verdict} size="small" color={verdict === 'accept' ? 'primary' : 'inherit'} onClick={() => judgeMarked(verdict)} sx={{ ml: 0, minWidth: 0, px: 0.75 }}>{label}</Button>
                ))}
                <FactHint suggestions={batchOf(marked, 'accept').judged} />
              </Box>
            ) : (
              <Box role="group" aria-label="Kinds" sx={{ display: 'flex', gap: 0.5, flexWrap: 'wrap', minHeight: 38, alignItems: 'center' }}>
                {kinds.map(([k, n]) => (
                  <Button
                    key={k} size="small" color="inherit" aria-pressed={kind === k} onClick={() => setKind(kind === k ? null : k)}
                    sx={{ ml: 0, minWidth: 0, px: 1, fontSize: 12, bgcolor: kind === k ? '#FFFFFF33' : '#FFFFFF0D', '&:hover': { bgcolor: '#FFFFFF26' } }}
                  >
                    {KINDS[k].label} {n}
                  </Button>
                ))}
              </Box>
            )}
          </Box>
          {groups.map((g) => (
            <Box key={g.key} component="section" aria-label={g.title} sx={{ mb: 1.5 }}>
              <Label sx={{ px: 1, mb: 0 }}>{g.title}</Label>
              {g.suggestions.map((s) => (
                <Row key={s.id} s={s} open={s.id === currentId} onOpen={() => setOpenId(s.id)} marked={marks[s.id] === s.version} onMark={(e) => mark([s], e.target.checked)} />
              ))}
            </Box>
          ))}
        </>
      }
    >
      {current && <SuggestionDetail key={current.id} s={current} controls={judging.controlsOf(current)} lore={lore} onOpen={onOpen} onOther={onOther} />}
    </Panes>
  )
}

export default SuggestionsView
