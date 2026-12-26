// PROTOTYPE. C: the lore as one document, by Person. Suggestions stand in it where they would land,
// like tracked changes, and are judged in place. The player floats in the corner.
import React from 'react'
import { Alert, Box, Button, Collapse, IconButton, Tooltip, Typography } from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import CheckIcon from '@mui/icons-material/Check'
import CloseIcon from '@mui/icons-material/Close'
import EditIcon from '@mui/icons-material/Edit'
import ScheduleIcon from '@mui/icons-material/Schedule'
import { clipCount, day, deleteEntry, dismissed, freshCount, judge, markSeen, nameOf, noteLength, problem, removeCitation, saveEntry, subject, takeBack, undo, useLore, waiting } from './store'
import { acceptLabel, btn, Citation, ClipVideo, conflicted, Changes, EMPTY, EntryForm, evidenceLine, faint, KINDS, Label, muted, Notes, show, Spellings, Tag, TypeTag, TYPES, useAll, useJudge, usePlayer, Words } from './parts'
import { setOpenId } from './PrototypeBar'

export const PlayerCtx = React.createContext(null)

const Proof = ({ citations = [], words, open, onRemove }) => {
  const player = React.useContext(PlayerCtx)
  return (
    <Collapse in={open} unmountOnExit>
      <Box sx={{ mt: 1 }}>
        <Words words={words} />
        {citations.map((c, i) => <Citation key={i} c={c} onPlay={player.play} active={player.cue?.c === c} onRemove={onRemove} />)}
      </Box>
    </Collapse>
  )
}
const ProofLink = ({ st, body, words, open, setOpen, fresh }) => (
  <Box component="span" onClick={() => setOpen(!open)} sx={{ fontSize: 13, color: '#66B2FF', cursor: 'pointer', whiteSpace: 'nowrap' }}>
    {evidenceLine(st, body, words)} {fresh > 0 && <Tag color="#3EE07F">{fresh} new</Tag>}
  </Box>
)

export const Entry = ({ e, change, onReview, flash }) => {
  const st = useLore()
  const wanted = new URLSearchParams(window.location.search).get('entry') === e.id
  const [open, setOpen] = React.useState(wanted)
  const [draft, setDraft] = React.useState(null)
  const fresh = freshCount(e)
  if (draft)
    return (
      <Box sx={{ my: 1, p: 2, bgcolor: '#FFFFFF0D', borderRadius: '10px' }}>
        <EntryForm value={draft} onChange={setDraft} />
        <Box sx={{ display: 'flex', gap: 1, mt: 2 }}>
          <Button variant="contained" disabled={Boolean(problem(draft))} onClick={() => { saveEntry(draft); setDraft(null) }} sx={btn}>Save</Button>
          <Button color="inherit" onClick={() => setDraft(null)} sx={btn}>Cancel</Button>
          <Button color="error" onClick={() => deleteEntry(e)} sx={{ ...btn, ml: 'auto' }}>Delete</Button>
        </Box>
      </Box>
    )
  return (
    <Box ref={(el) => wanted && el?.scrollIntoView({ block: 'center' })} id={`doc-${e.id}`} sx={{ py: 1, px: flash ? 1 : 0, borderRadius: '8px', bgcolor: flash ? '#3399FF1F' : 'transparent', '&:hover .tools': { opacity: 1 } }}>
      <Box sx={{ display: 'flex', gap: 1, alignItems: 'baseline' }}>
        <Typography sx={{ fontSize: 15, flex: 1, lineHeight: 1.55, color: '#FFFFFFD9' }}>
          <b style={{ color: 'white' }}>{e.name}.</b> {e.explanation}{' '}
          <ProofLink st={st} body={e} words={e.words} open={open} setOpen={(v) => { setOpen(v); if (!v && fresh) markSeen(e.id) }} fresh={fresh} />
        </Typography>
        <Tooltip title={`Edit. Last changed by ${e.changedBy}, ${day(e.changedAt)}`}>
          <IconButton className="tools" size="small" onClick={() => setDraft(e)} sx={{ opacity: { xs: 1, md: 0 }, '&:focus': { opacity: 1 } }}><EditIcon sx={{ fontSize: 16 }} /></IconButton>
        </Tooltip>
      </Box>
      <Collapse in={open} unmountOnExit><Box sx={{ mt: 1 }}><Spellings body={e} /></Box></Collapse>
      <Proof citations={e.citations} words={e.words} open={open} onRemove={(c) => removeCitation(e.id, c)} />
      {change && <Proposal s={change} onReview={onReview} />}
    </Box>
  )
}

export const Proposal = ({ s, onReview }) => {
  const st = useLore()
  useAll()
  const [open, setOpen] = React.useState(false)
  const setGone = React.useContext(GoneCtx)
  const j = useJudge(s, (_, g) => g && setGone(g))
  const b = subject(s)
  const color = s.returned ? '#CE93D8' : TYPES[s.type].color
  const clash = s.type === 'change' && conflicted(s).length > 0
  const tool = (title, Icon, fn, c, off) => <Tooltip title={title}><span><IconButton size="small" aria-label={title} disabled={off} onClick={fn} sx={{ color: c, bgcolor: '#FFFFFF0D' }}><Icon sx={{ fontSize: 18 }} /></IconButton></span></Tooltip>
  return (
    <Box onMouseEnter={() => setOpenId(s.id)} id={`doc-${s.id}`} sx={{ my: 1, px: 1.5, py: 1.25, bgcolor: `${color}14`, border: `1px dashed ${color}80`, borderRadius: '10px' }}>
      <Notes s={s} j={j} />
      <Box sx={{ display: 'flex', gap: 1.5, alignItems: 'flex-start' }}>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          {j.draft ? <EntryForm value={j.draft} onChange={j.setDraft} /> : s.type === 'new' ? (
            <Typography sx={{ fontSize: 15, lineHeight: 1.55 }}><b>{b.name}.</b> {b.explanation} <ProofLink st={st} body={s.body} words={s.words} open={open} setOpen={setOpen} /></Typography>
          ) : s.type === 'remove' ? (
            <Typography sx={{ fontSize: 15 }}><b>Remove this entry.</b> {s.reason}</Typography>
          ) : clash ? <Changes s={s} picks={j.picks} setPick={j.setPick} /> : (
            Object.entries(s.changes).map(([k, c]) => (
              <Typography key={k} sx={{ fontSize: 15 }}><Box component="del" sx={{ color: '#FF99A2' }}>{show(c.old)}</Box> <Box component="ins" sx={{ color: '#6AE79C', textDecoration: 'none' }}>{show(c.new)}</Box></Typography>
            ))
          )}
          {s.type === 'change' && !j.draft && <ProofLink st={st} body={s.body} open={open} setOpen={setOpen} />}
          <Collapse in={open || Boolean(j.draft)} unmountOnExit>
            {!j.draft && s.type === 'new' && <Box sx={{ mt: 1 }}><Spellings body={b} /></Box>}
            <Label sx={{ mt: 1 }}>Why the agent suggests it</Label>
            <Typography sx={{ fontSize: 14, color: muted }}>{s.reason}</Typography>
          </Collapse>
          <Proof citations={s.body.citations} words={s.words} open={open || Boolean(j.draft)} />
          {onReview && <Box component="span" onClick={() => onReview(s.id)} sx={{ fontSize: 13, color: '#66B2FF', cursor: 'pointer', display: 'block', mt: 0.5 }}>Review with clips</Box>}
          {j.blocked && <Typography sx={{ fontSize: 13, color: '#FFDC48', mt: 0.5 }}>{j.blocked}</Typography>}
        </Box>
        <Box sx={{ display: 'flex', gap: 0.5, flexShrink: 0 }}>
          {tool(acceptLabel(s, j.draft), CheckIcon, j.accept, '#3EE07F', Boolean(j.blocked))}
          {s.type !== 'remove' && tool(j.draft ? 'Drop edits' : 'Edit before accepting', EditIcon, j.edit, '#66B2FF')}
          {tool('Not yet: may come back with later evidence', ScheduleIcon, j.notyet, muted)}
          {tool('Never', CloseIcon, j.never, muted)}
        </Box>
      </Box>
    </Box>
  )
}

export const GoneCtx = React.createContext(() => {})
export default function VariantC() {
  const st = useLore()
  const player = usePlayer()
  const [gone, setGone] = React.useState(null)
  const [adding, setAdding] = React.useState(null)
  const [old, setOld] = React.useState(false)
  const [onlyNew, setOnlyNew] = React.useState(false)
  const w = waiting(st)
  const news = w.filter((s) => s.type === 'new')
  const about = (p) => (x) => (p ? x.persons.includes(p) : !x.persons.length)
  const sections = [...st.persons, null].map((p) => {
    const es = st.entries.filter(about(p))
    const ns = news.filter((s) => about(p)(s.body))
    const ch = w.filter((s) => s.type !== 'new' && es.some((e) => e.id === s.entry))
    return { p, es, ns, count: ns.length + ch.length }
  }).filter((x) => x.es.length || x.ns.length)
  const last = st.history[st.history.length - 1]
  return (
    <PlayerCtx.Provider value={player}>
      <GoneCtx.Provider value={setGone}>
        <Box sx={{ display: 'flex', gap: 4, pb: 12 }}>
          <Box sx={{ width: 170, flexShrink: 0, position: 'sticky', top: 0, alignSelf: 'flex-start', pt: 1, display: { xs: 'none', md: 'block' } }}>
            {sections.map(({ p, count }) => (
              <Box key={p || '-'} onClick={() => document.getElementById(`lore-${p || 'all'}`)?.scrollIntoView({ behavior: 'smooth' })} sx={{ display: 'flex', py: 0.75, px: 1, borderRadius: '8px', cursor: 'pointer', '&:hover': { bgcolor: '#FFFFFF0D' } }}>
                <Typography sx={{ flex: 1, fontSize: 14, fontWeight: 600 }}>{p || 'Whole group'}</Typography>
                {count > 0 && <Tag color="#66B2FF">{count}</Tag>}
              </Box>
            ))}
            <Box sx={{ mt: 2, display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 0.5 }}>
              <Button size="small" startIcon={<AddIcon />} onClick={() => setAdding(EMPTY)} sx={{ ml: 0 }}>Add entry</Button>
              <Button size="small" color="inherit" onClick={() => setOnlyNew(!onlyNew)} sx={{ ml: 0 }}>{onlyNew ? 'Show everything' : 'Only what waits'}</Button>
              {last && <Button size="small" color="inherit" onClick={undo} sx={{ ml: 0 }}>Undo</Button>}
            </Box>
            <Typography sx={{ fontSize: 12, color: faint, mt: 2, px: 1 }}>{noteLength(st).toLocaleString('en-US')} characters for every reader</Typography>
          </Box>
          <Box sx={{ flex: 1, minWidth: 0, maxWidth: 820 }}>
            {gone && <Alert severity="info" onClose={() => setGone(null)}>{gone}</Alert>}
            {adding && (
              <Box sx={{ my: 1, p: 2, bgcolor: '#FFFFFF0D', borderRadius: '10px' }}>
                <EntryForm value={adding} onChange={setAdding} />
                <Box sx={{ display: 'flex', gap: 1, mt: 2 }}>
                  <Button variant="contained" disabled={Boolean(problem(adding))} onClick={() => { saveEntry(adding); setAdding(null) }} sx={btn}>Save</Button>
                  <Button color="inherit" onClick={() => setAdding(null)} sx={btn}>Cancel</Button>
                </Box>
              </Box>
            )}
            {sections.filter((x) => !onlyNew || x.count).map(({ p, es, ns, count }) => (
              <Box key={p || '-'} id={`lore-${p || 'all'}`} sx={{ mb: 5 }}>
                <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 2 }}>
                  <Typography sx={{ fontSize: 26, fontWeight: 800, letterSpacing: '-0.02em', flex: 1 }}>{p || 'The whole group'}</Typography>
                  {ns.length > 1 && <Button size="small" onClick={() => ns.forEach((s) => judge(s.id, 'accept'))} sx={{ ml: 0 }}>Accept all {ns.length}</Button>}
                </Box>
                {Object.entries(KINDS).map(([k, d]) => {
                  const change = (e) => w.find((s) => s.entry === e.id)
                  const a = es.filter((e) => e.kind === k && (!onlyNew || change(e)))
                  const b = ns.filter((s) => s.body.kind === k)
                  return a.length + b.length > 0 && (
                    <Box key={k} sx={{ mt: 1.5 }}>
                      <Typography sx={{ fontSize: 13, fontWeight: 700, color: d.color }}>{d.plural}</Typography>
                      {a.map((e) => <Entry key={e.id} e={e} change={change(e)} />)}
                      {b.map((s) => <Proposal key={s.id} s={s} />)}
                    </Box>
                  )
                })}
              </Box>
            ))}
            {dismissed(st).length > 0 && (
              <Box>
                <Button color="inherit" onClick={() => setOld(!old)} sx={btn}>{old ? 'Hide' : 'Show'} {dismissed(st).length} dismissed</Button>
                <Collapse in={old}>
                  {dismissed(st).map((s) => (
                    <Box key={s.id} sx={{ display: 'flex', gap: 1, alignItems: 'baseline', py: 0.75 }}>
                      <Typography sx={{ flex: 1, fontSize: 14, color: faint }}>
                        <Tag color={s.state === 'never' ? '#FF7A86' : '#FFDC48'}>{s.state === 'never' ? 'Never' : 'Not yet'}</Tag> <b>{nameOf(s)}.</b> {subject(s).explanation} {s.deletedEntry ? 'Entry deleted' : 'Dismissed'} by {s.judgedBy}, {day(s.judged)}
                      </Typography>
                      <Button size="small" onClick={() => takeBack(s.id)} sx={{ ml: 0 }}>Take back</Button>
                      {!s.deletedEntry && <Button size="small" onClick={() => judge(s.id, 'accept')} sx={{ ml: 0 }}>Accept</Button>}
                    </Box>
                  ))}
                </Collapse>
              </Box>
            )}
          </Box>
        </Box>
        {player.cue && (
          <Box sx={{ position: 'fixed', right: 24, bottom: 76, width: { xs: 'calc(100vw - 48px)', sm: 460 }, zIndex: 1300, bgcolor: '#041223', borderRadius: '12px', p: 1, boxShadow: '0 16px 48px #000000CC' }}>
            <Box sx={{ display: 'flex', alignItems: 'center', px: 1 }}>
              <Typography noWrap sx={{ flex: 1, fontSize: 13 }}>„{player.cue.c.quote}“</Typography>
              <IconButton size="small" onClick={player.stop} aria-label="Close player"><CloseIcon sx={{ fontSize: 18 }} /></IconButton>
            </Box>
            <ClipVideo cue={player.cue} />
          </Box>
        )}
      </GoneCtx.Provider>
    </PlayerCtx.Provider>
  )
}
