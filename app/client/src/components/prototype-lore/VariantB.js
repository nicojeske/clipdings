// PROTOTYPE. B: one at a time. The tab is a wall of profiles; judging is a full-screen mode that
// plays the evidence by itself, one suggestion after the other.
import React from 'react'
import { Alert, Box, Button, Dialog, IconButton, LinearProgress, TextField, Typography } from '@mui/material'
import CloseIcon from '@mui/icons-material/Close'
import { dialogPaperSx, inputSx } from '../../common/modalStyles'
import { clipCount, day, deleteEntry, dismissed, freshCount, judge, markSeen, nameOf, noteLength, problem, removeCitation, saveEntry, subject, takeBack, undo, useLore, waiting } from './store'
import { acceptLabel, Changes, Citation, ClipVideo, EMPTY, EntryForm, evidenceLine, faint, Key, KINDS, KindTag, Label, muted, Notes, Spellings, Tag, TypeTag, useAll, useJudge, useKeys, usePlayer, Words } from './parts'
import { setOpenId } from './PrototypeBar'

const big = { ml: 0, px: 3, py: 1.25, fontSize: 16, flex: { xs: '1 1 40%', sm: '0 0 auto' } }

const Card = ({ s, onDone }) => {
  useAll()
  const j = useJudge(s, onDone)
  const player = usePlayer()
  const b = subject(s)
  const cites = s.body.citations || []
  React.useEffect(() => { setOpenId(s.id); if (cites[0]) player.play(cites[0]) }, [s.id]) // eslint-disable-line
  const at = cites.indexOf(player.cue?.c)
  const next = () => !j.draft && cites[at + 1] && player.play(cites[at + 1])
  useKeys({ a: j.accept, e: j.edit, n: j.notyet, x: j.never, digit: (d) => cites[d - 1] && player.play(cites[d - 1]) })
  return (
    <Box sx={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' }}>
      <Box sx={{ flex: 1, minHeight: 0, overflowY: 'auto', width: '100%', maxWidth: 1180, mx: 'auto', px: 3, pt: 1 }}>
        <Notes s={s} j={j} />
        {cites.length > 0 && (
          <>
            <ClipVideo cue={player.cue} onPast={next} sx={{ maxHeight: '44vh' }} />
            <Box sx={{ display: 'flex', gap: 0.5, my: 1 }}>
              {cites.map((c, i) => <Box key={i} onClick={() => player.play(c)} sx={{ flex: 1, height: 6, borderRadius: 3, cursor: 'pointer', bgcolor: i === at ? '#3399FF' : i < at ? '#3399FF66' : '#FFFFFF26' }} />)}
            </Box>
            {at >= 0 && <Citation c={cites[at]} onPlay={player.play} />}
          </>
        )}
        <Words words={s.words} />
        <Box sx={{ mt: 2, mb: 3 }}>
          <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', mb: 1, flexWrap: 'wrap' }}>
            <Typography sx={{ fontSize: 28, fontWeight: 800, letterSpacing: '-0.02em' }}>{nameOf(s)}</Typography>
            <KindTag kind={b.kind} /> <TypeTag s={s} />
            {b.persons.length > 0 && <Typography sx={{ color: muted }}>about {b.persons.join(', ')}</Typography>}
          </Box>
          {j.draft ? <Box sx={{ maxWidth: 760 }}><EntryForm value={j.draft} onChange={j.setDraft} /></Box> : (
            <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', md: '3fr 2fr' }, gap: 4 }}>
              <Box>
                {s.type === 'change' ? <Changes s={s} picks={j.picks} setPick={j.setPick} /> : <Typography sx={{ fontSize: 17, lineHeight: 1.5, textDecoration: s.type === 'remove' ? 'line-through' : 'none' }}>{b.explanation}</Typography>}
              </Box>
              <Box>
                {s.type === 'new' && <><Label>Spellings</Label><Spellings body={b} /></>}
                <Label sx={{ mt: 1.5 }}>Why the agent suggests it</Label>
                <Typography sx={{ fontSize: 14, color: muted }}>{s.reason}</Typography>
              </Box>
            </Box>
          )}
        </Box>
      </Box>
      <Box sx={{ borderTop: '1px solid #FFFFFF14', pt: 2, pb: 9, px: 3, display: 'flex', gap: 1.5, justifyContent: 'center', alignItems: 'center', flexWrap: 'wrap' }}>
        <Button color="inherit" onClick={j.never} sx={{ ...big, bgcolor: '#FFFFFF0D' }}>Never<Key>X</Key></Button>
        <Button color="inherit" onClick={j.notyet} sx={{ ...big, bgcolor: '#FFFFFF0D' }}>Not yet<Key>N</Key></Button>
        {s.type !== 'remove' && <Button onClick={j.edit} sx={{ ...big, bgcolor: '#FFFFFF0D' }}>{j.draft ? 'Drop edits' : 'Edit'}<Key>E</Key></Button>}
        <Button variant="contained" onClick={j.accept} disabled={Boolean(j.blocked)} sx={big}>{acceptLabel(s, j.draft)}<Key>A</Key></Button>
        {j.blocked && <Typography sx={{ fontSize: 13, color: '#FFDC48' }}>{j.blocked}</Typography>}
      </Box>
    </Box>
  )
}

const JudgeMode = ({ onClose }) => {
  const st = useLore()
  const list = waiting(st)
  const [start] = React.useState(st.recent.length)
  const [skipped, setSkipped] = React.useState([])
  const [gone, setGone] = React.useState(null)
  const queue = [...list.filter((s) => !skipped.includes(s.id)), ...list.filter((s) => skipped.includes(s.id))]
  const done = st.recent.length - start
  const s = queue[0]
  useKeys({ u: undo, s: () => s && setSkipped([...skipped.filter((x) => x !== s.id), s.id]) })
  const total = done + list.length
  return (
    <Dialog fullScreen open onClose={onClose} PaperProps={{ sx: { bgcolor: '#041223', backgroundImage: 'none', borderRadius: 0 } }}>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, px: 3, py: 1.5 }}>
        <Typography sx={{ fontSize: 14, color: muted, whiteSpace: 'nowrap' }}>{Math.min(done + 1, total)} of {total}</Typography>
        <LinearProgress variant="determinate" value={total ? (100 * done) / total : 100} sx={{ flex: 1, borderRadius: 2 }} />
        <Button color="inherit" disabled={!st.recent.length} onClick={undo}>Undo<Key>U</Key></Button>
        {s && <Button color="inherit" onClick={() => setSkipped([...skipped.filter((x) => x !== s.id), s.id])}>Later<Key>S</Key></Button>}
        <IconButton onClick={onClose} aria-label="Close"><CloseIcon /></IconButton>
      </Box>
      {gone && <Alert severity="info" onClose={() => setGone(null)} sx={{ mx: 3 }}>{gone}</Alert>}
      {s ? <Card key={s.id} s={s} onDone={(_, g) => setGone(g)} /> : (
        <Box sx={{ maxWidth: 640, mx: 'auto', pt: 6, width: '100%', px: 3, overflowY: 'auto' }}>
          <Typography variant="h4" sx={{ mb: 2 }}>All judged</Typography>
          {st.recent.map((r) => (
            <Box key={r.id} sx={{ display: 'flex', gap: 1, py: 0.5 }}>
              <Typography sx={{ flex: 1 }}>{r.name}</Typography>
              <Tag color={r.verdict === 'accept' ? '#3EE07F' : '#B2BAC2'}>{r.verdict === 'accept' ? (r.edited ? 'Accepted with edits' : 'Accepted') : r.verdict === 'never' ? 'Never' : 'Not yet'}</Tag>
            </Box>
          ))}
          <Button variant="contained" onClick={onClose} sx={{ mt: 3 }}>To the lore</Button>
        </Box>
      )}
    </Dialog>
  )
}

const EntryDialog = ({ entry, onClose }) => {
  const st = useLore()
  const live = st.entries.find((e) => e.id === entry.id) || entry
  const [draft, setDraft] = React.useState(entry)
  const player = usePlayer()
  return (
    <Dialog open onClose={onClose} maxWidth="md" fullWidth PaperProps={{ sx: dialogPaperSx }}>
      <Box sx={{ p: 3 }}>
        <Typography variant="h6">{entry.id ? entry.name : 'New entry'}</Typography>
        {entry.id && <Typography sx={{ fontSize: 12, color: faint, mb: 1 }}>Last changed by {entry.changedBy}, {day(entry.changedAt)} · began {entry.origin === 'hand' ? 'by hand' : 'as a suggestion'}</Typography>}
        <EntryForm value={draft} onChange={setDraft} />
        <Box sx={{ mt: 2 }}>
          <Words words={live.words} />
          <ClipVideo cue={player.cue} sx={{ maxHeight: 280, mb: 1 }} />
          {live.citations.map((c, i) => <Citation key={i} c={c} onPlay={player.play} active={player.cue?.c === c} onRemove={(x) => removeCitation(live.id, x)} />)}
        </Box>
        <Box sx={{ display: 'flex', gap: 1, mt: 2 }}>
          <Button variant="contained" disabled={Boolean(problem(draft))} onClick={() => { saveEntry({ ...draft, citations: live.citations.map((c) => ({ ...c, fresh: false })) }); onClose() }}>Save</Button>
          <Button color="inherit" onClick={() => { live.id && markSeen(live.id); onClose() }}>Cancel</Button>
          {entry.id && <Button color="error" sx={{ ml: 'auto' }} onClick={() => { deleteEntry(live); onClose() }}>Delete</Button>}
        </Box>
      </Box>
    </Dialog>
  )
}

export default function VariantB() {
  const st = useLore()
  const [judging, setJudging] = React.useState(false)
  const [edit, setEdit] = React.useState(null)
  const [q, setQ] = React.useState('')
  const [old, setOld] = React.useState(false)
  React.useEffect(() => {
    const id = new URLSearchParams(window.location.search).get('entry')
    if (id && st.ready) setEdit(st.entries.find((e) => e.id === id) || null)
  }, [st.ready]) // eslint-disable-line
  const n = waiting(st).length
  const list = st.entries.filter((e) => JSON.stringify([e.name, e.explanation, e.spellings, e.misheard, e.persons]).toLowerCase().includes(q.toLowerCase()))
  const groups = [...st.persons, null].map((p) => [p, list.filter((e) => (p ? e.persons.includes(p) : !e.persons.length))]).filter(([, l]) => l.length)
  return (
    <Box sx={{ pb: 10, pt: 1 }}>
      {n > 0 && (
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, flexWrap: 'wrap', bgcolor: '#3399FF1F', borderRadius: '12px', p: 2.5, mb: 3 }}>
          <Box sx={{ flex: 1, minWidth: 240 }}>
            <Typography sx={{ fontSize: 18, fontWeight: 700 }}>{n} {n === 1 ? 'suggestion waits' : 'suggestions wait'}</Typography>
            <Typography noWrap sx={{ fontSize: 14, color: muted, maxWidth: 700 }}>{waiting(st).map(nameOf).join(', ')}</Typography>
          </Box>
          <Button variant="contained" size="large" onClick={() => setJudging(true)}>Go through them</Button>
        </Box>
      )}
      <Box sx={{ display: 'flex', gap: 2, alignItems: 'center', mb: 2, flexWrap: 'wrap' }}>
        <TextField size="small" placeholder="Search the lore" value={q} onChange={(e) => setQ(e.target.value)} sx={{ ...inputSx, width: 280 }} />
        <Button onClick={() => setEdit(EMPTY)}>Add an entry</Button>
        <Typography sx={{ fontSize: 12, color: faint, ml: 'auto' }}>{st.entries.length} entries, {noteLength(st).toLocaleString('en-US')} characters for every reader</Typography>
      </Box>
      <Box sx={{ columnWidth: 340, columnGap: 2 }}>
        {groups.map(([p, l]) => (
          <Box key={p || '-'} sx={{ breakInside: 'avoid', bgcolor: '#FFFFFF0D', borderRadius: '12px', p: 2, mb: 2 }}>
            <Typography sx={{ fontSize: 20, fontWeight: 800, mb: 1 }}>{p || 'The whole group'}</Typography>
            {Object.entries(KINDS).map(([k, d]) => {
              const es = l.filter((e) => e.kind === k)
              return es.length > 0 && (
                <Box key={k} sx={{ mb: 1.5 }}>
                  <Typography sx={{ fontSize: 12, fontWeight: 700, color: d.color }}>{d.plural}</Typography>
                  {es.map((e) => (
                    <Box key={e.id} onClick={() => setEdit(e)} sx={{ py: 0.75, cursor: 'pointer', '&:hover .n': { color: '#66B2FF' } }}>
                      <Typography className="n" sx={{ fontSize: 14, fontWeight: 600 }}>{e.name} {freshCount(e) > 0 && <Tag color="#3EE07F">{freshCount(e)} new {freshCount(e) === 1 ? 'clip' : 'clips'}</Tag>}</Typography>
                      <Typography sx={{ fontSize: 13, color: muted, display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>{e.explanation}</Typography>
                    </Box>
                  ))}
                </Box>
              )
            })}
          </Box>
        ))}
      </Box>
      {!st.entries.length && <Typography sx={{ color: muted, textAlign: 'center', py: 6 }}>No lore yet. Accept some suggestions, or add an entry.</Typography>}
      {dismissed(st).length > 0 && <Button color="inherit" onClick={() => setOld(true)}>{dismissed(st).length} dismissed</Button>}
      {old && (
        <Dialog open onClose={() => setOld(false)} maxWidth="sm" fullWidth PaperProps={{ sx: dialogPaperSx }}>
          <Box sx={{ p: 3 }}>
            <Typography variant="h6" sx={{ mb: 1 }}>Dismissed</Typography>
            {dismissed(st).map((s) => (
              <Box key={s.id} sx={{ py: 1, borderTop: '1px solid #FFFFFF14' }}>
                <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
                  <Typography sx={{ fontWeight: 600, fontSize: 14, flex: 1 }}>{nameOf(s)} <Tag color={s.state === 'never' ? '#FF7A86' : '#FFDC48'}>{s.state === 'never' ? 'Never' : 'Not yet'}</Tag></Typography>
                  <Button size="small" sx={{ ml: 0 }} onClick={() => takeBack(s.id)}>Take back</Button>
                  {!s.deletedEntry && <Button size="small" sx={{ ml: 0 }} onClick={() => judge(s.id, 'accept')}>Accept</Button>}
                </Box>
                <Typography sx={{ fontSize: 13, color: faint }}>{s.deletedEntry ? 'Entry deleted' : 'Dismissed'} by {s.judgedBy}, {day(s.judged)} · {evidenceLine(st, subject(s))}</Typography>
              </Box>
            ))}
          </Box>
        </Dialog>
      )}
      {judging && <JudgeMode onClose={() => setJudging(false)} />}
      {edit && <EntryDialog entry={edit} onClose={() => setEdit(null)} />}
    </Box>
  )
}
