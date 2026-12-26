// PROTOTYPE. D: A and C joined, after the first look. Suggestions are reviewed in the inbox (A). The
// lore is one page per Person (C), its table of contents under the Person's name on the left. What
// waits for a Person stands in place on that page too; the two lead to each other.
import React from 'react'
import { Alert, Box, Button, IconButton, InputAdornment, TextField, ToggleButton, ToggleButtonGroup, Typography } from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import CloseIcon from '@mui/icons-material/Close'
import SearchIcon from '@mui/icons-material/Search'
import { inputSx } from '../../common/modalStyles'
import { dismissed, freshCount, nameOf, noteLength, problem, saveEntry, subject, undo, useLore, waiting } from './store'
import { btn, ClipVideo, EMPTY, EmptyBox, EntryForm, faint, Key, KINDS, Label, muted, Tag, TypeTag, useKeys, usePlayer } from './parts'
import { Dismissed, Panes, Waiting } from './VariantA'
import { Entry, GoneCtx, PlayerCtx, Proposal } from './VariantC'

const ALL = 'all'
const about = (p) => (x) => (p === ALL ? !x.persons.length : x.persons.includes(p))
const title = (p) => (p === ALL ? 'The whole group' : p)
const words = (x) => JSON.stringify([x.name, x.explanation, x.spellings, x.misheard, x.persons]).toLowerCase()

const Lore = ({ person, setPerson, target, onReview }) => {
  const st = useLore()
  const player = usePlayer()
  const [q, setQ] = React.useState('')
  const [adding, setAdding] = React.useState(null)
  const [gone, setGone] = React.useState(null)
  const [flash, setFlash] = React.useState(target)
  const w = waiting(st)
  const parts = (p) => ({ es: st.entries.filter(about(p)), ns: w.filter((s) => s.type === 'new' && about(p)(s.body)) })
  const changeOf = (e) => w.find((s) => s.entry === e.id)
  const persons = [...st.persons, ALL].filter((p) => parts(p).es.length + parts(p).ns.length)
  const at = persons.includes(person) ? person : persons[0]
  const { es, ns } = at ? parts(at) : { es: [], ns: [] }
  const jump = (p, id) => { setPerson(p); setFlash(id); setQ('') }
  React.useEffect(() => {
    if (flash) document.getElementById(`doc-${flash}`)?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  }, [flash, at])
  const line = (p, x, name, extra) => (
    <Box key={x.id + p} onClick={() => jump(p, x.id)} sx={{ display: 'flex', alignItems: 'center', gap: 1, pl: 2, pr: 1, py: 0.5, borderRadius: '6px', cursor: 'pointer', '&:hover': { bgcolor: '#FFFFFF0D' } }}>
      <Box sx={{ width: 7, height: 7, borderRadius: '50%', flexShrink: 0, bgcolor: KINDS[subject(x.type ? x : { type: 'new', body: x }).kind].color }} />
      <Typography noWrap sx={{ fontSize: 13, color: muted, flex: 1 }}>{name}</Typography>
      {extra}
    </Box>
  )
  const toc = (p, hit = () => true) => {
    const x = parts(p)
    return Object.keys(KINDS).flatMap((k) => [
      ...x.es.filter((e) => e.kind === k && hit(e)).map((e) => line(p, e, e.name, changeOf(e) ? <TypeTag s={changeOf(e)} /> : freshCount(e) > 0 && <Tag color="#3EE07F">{freshCount(e)} new</Tag>)),
      ...x.ns.filter((s) => s.body.kind === k && hit(s.body)).map((s) => line(p, s, nameOf(s), <TypeTag s={s} />)),
    ])
  }
  const n = ns.length + es.filter(changeOf).length
  return (
    <PlayerCtx.Provider value={player}>
      <GoneCtx.Provider value={setGone}>
        <Panes list={
          <>
            <Box sx={{ display: 'flex', gap: 1, mb: 1, pt: 0.5 }}>
              <TextField size="small" placeholder="Search all lore" value={q} onChange={(e) => setQ(e.target.value)} sx={{ ...inputSx, flex: 1 }} InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> }} />
              <Button startIcon={<AddIcon />} onClick={() => setAdding({ ...EMPTY, persons: at && at !== ALL ? [at] : [] })} sx={btn}>Add</Button>
            </Box>
            {persons.map((p) => {
              const x = parts(p)
              const waits = x.ns.length + x.es.filter(changeOf).length
              const found = q ? toc(p, (b) => words(b).includes(q.toLowerCase())) : null
              if (found && !found.length) return null
              const open = p === at && !q
              return (
                <Box key={p} sx={{ mb: 0.5 }}>
                  <Box onClick={() => { setPerson(p); setFlash(null); setQ('') }} sx={{ display: 'flex', alignItems: 'center', gap: 1, px: 1, py: 0.75, borderRadius: '8px', cursor: 'pointer', bgcolor: open ? '#3399FF26' : 'transparent', '&:hover': { bgcolor: open ? '#3399FF26' : '#FFFFFF0D' } }}>
                    <Typography sx={{ fontSize: 15, fontWeight: 700, flex: 1 }}>{title(p)}</Typography>
                    <Typography sx={{ fontSize: 12, color: faint }}>{x.es.length}</Typography>
                    {waits > 0 && <Tag color="#66B2FF">{waits} to review</Tag>}
                  </Box>
                  {(open || found) && <Box sx={{ my: 0.5 }}>{found || toc(p)}</Box>}
                </Box>
              )
            })}
            {!persons.length && <Typography sx={{ color: faint, fontSize: 14, p: 1 }}>No lore yet.</Typography>}
          </>
        }>
          <Box sx={{ maxWidth: 820, pb: 12, pr: 1 }}>
            {gone && <Alert severity="info" onClose={() => setGone(null)}>{gone}</Alert>}
            {adding && (
              <Box sx={{ mb: 3, p: 2, bgcolor: '#FFFFFF0D', borderRadius: '10px' }}>
                <EntryForm value={adding} onChange={setAdding} />
                <Box sx={{ display: 'flex', gap: 1, mt: 2 }}>
                  <Button variant="contained" disabled={Boolean(problem(adding))} onClick={() => { const id = saveEntry(adding); setPerson(adding.persons[0] || ALL); setFlash(id); setAdding(null) }} sx={btn}>Save</Button>
                  <Button color="inherit" onClick={() => setAdding(null)} sx={btn}>Cancel</Button>
                </Box>
              </Box>
            )}
            {at ? (
              <>
                <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 2, flexWrap: 'wrap' }}>
                  <Typography sx={{ fontSize: 28, fontWeight: 800, letterSpacing: '-0.02em' }}>{title(at)}</Typography>
                  {n > 0 && <Button size="small" sx={{ ml: 0 }} onClick={() => onReview((ns[0] || changeOf(es.find(changeOf))).id)}>Review {n} with clips</Button>}
                </Box>
                {Object.entries(KINDS).map(([k, d]) => {
                  const a = es.filter((e) => e.kind === k)
                  const b = ns.filter((s) => s.body.kind === k)
                  return a.length + b.length > 0 && (
                    <Box key={k} sx={{ mt: 2 }}>
                      <Typography sx={{ fontSize: 13, fontWeight: 700, color: d.color }}>{d.plural}</Typography>
                      {a.map((e) => <Entry key={e.id} e={e} change={changeOf(e)} onReview={onReview} flash={flash === e.id} />)}
                      {b.map((s) => <Proposal key={s.id} s={s} onReview={onReview} />)}
                    </Box>
                  )
                })}
              </>
            ) : !adding && <EmptyBox>Accept some suggestions, or add an entry.</EmptyBox>}
          </Box>
        </Panes>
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

export default function VariantD() {
  const st = useLore()
  const linked = st.entries.find((e) => e.id === new URLSearchParams(window.location.search).get('entry'))
  const [tab, setTab] = React.useState(linked || !waiting(st).length ? 'lore' : 'waiting')
  const [person, setPerson] = React.useState(linked ? linked.persons[0] || ALL : null)
  const [target, setTarget] = React.useState(linked?.id || null)
  const [review, setReview] = React.useState(null)
  const last = st.history[st.history.length - 1]
  useKeys({ u: undo }, tab !== 'waiting')
  const toLore = (p, id) => { setPerson(p); setTarget(id); setTab('lore') }
  // What is already known, next to the suggestion under review.
  const context = (s) => {
    const ps = subject(s).persons.length ? subject(s).persons : [ALL]
    return ps.map((p) => {
      const known = st.entries.filter(about(p))
      return (
        <Box key={p} sx={{ mt: 2 }}>
          <Label>{p === ALL ? 'Already known about the whole group' : `Already known about ${p}`}</Label>
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
            {known.map((e) => (
              <Box key={e.id} title={e.explanation} onClick={() => toLore(p, e.id)} sx={{ fontSize: 13, px: 1, py: 0.25, borderRadius: '6px', cursor: 'pointer', bgcolor: `${KINDS[e.kind].color}1F`, '&:hover': { bgcolor: `${KINDS[e.kind].color}40` } }}>{e.name}</Box>
            ))}
            {!known.length && <Typography sx={{ fontSize: 13, color: faint }}>Nothing yet</Typography>}
          </Box>
        </Box>
      )
    })
  }
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 100px)' }}>
      <Box sx={{ display: 'flex', gap: 2, alignItems: 'center', mb: 2, flexWrap: 'wrap' }}>
        <ToggleButtonGroup exclusive size="small" value={tab} onChange={(_, v) => { if (v) { setTab(v); setTarget(null); setReview(null) } }}>
          <ToggleButton value="waiting" sx={{ px: 2 }}>Review {waiting(st).length}</ToggleButton>
          <ToggleButton value="lore" sx={{ px: 2 }}>Lore {st.entries.length}</ToggleButton>
          <ToggleButton value="dismissed" sx={{ px: 2 }}>Dismissed {dismissed(st).length}</ToggleButton>
        </ToggleButtonGroup>
        {last && <Button size="small" onClick={undo} sx={{ ml: 0 }}>Undo "{last.label}"<Key>U</Key></Button>}
        <Typography sx={{ fontSize: 12, color: faint, ml: 'auto' }}>Every reader gets {noteLength(st).toLocaleString('en-US')} characters of lore</Typography>
      </Box>
      {tab === 'waiting' && <Waiting key={review} grouped initial={review} context={context} />}
      {tab === 'lore' && <Lore person={person} setPerson={setPerson} target={target} onReview={(id) => { setReview(id); setTab('waiting') }} />}
      {tab === 'dismissed' && <Dismissed />}
    </Box>
  )
}
