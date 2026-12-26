// PROTOTYPE. A: inbox. A list on the left, the open one on the right with its player, keys for all.
import React from 'react'
import { Alert, Box, Button, Checkbox, InputAdornment, TextField, ToggleButton, ToggleButtonGroup, Typography } from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import SearchIcon from '@mui/icons-material/Search'
import { checkboxSx, inputSx } from '../../common/modalStyles'
import { clipCount, day, deleteEntry, dismissed, freshCount, judge, markSeen, nameOf, noteLength, problem, removeCitation, saveEntry, subject, takeBack, undo, useLore, waiting } from './store'
import { acceptLabel, btn, Changes, Citation, ClipVideo, EMPTY, EmptyBox, EntryForm, evidenceLine, faint, Key, KINDS, KindTag, Label, muted, Notes, Spellings, Tag, TypeTag, useAll, useJudge, useKeys, usePlayer, Words } from './parts'
import { setOpenId } from './PrototypeBar'

export const Row = ({ open, onClick, kind, title, sub, right, check }) => (
  <Box onClick={onClick} ref={(el) => open && el?.scrollIntoView({ block: 'nearest' })}
    sx={{ display: 'flex', alignItems: 'center', gap: 1, px: 1, py: 1, borderRadius: '8px', cursor: 'pointer', bgcolor: open ? '#3399FF26' : 'transparent', '&:hover': { bgcolor: open ? '#3399FF26' : '#FFFFFF0D' } }}>
    {check}
    <Box sx={{ width: 8, height: 8, borderRadius: '50%', bgcolor: KINDS[kind].color, flexShrink: 0 }} />
    <Box sx={{ flex: 1, minWidth: 0 }}>
      <Typography noWrap sx={{ fontSize: 14, fontWeight: 600, color: 'white' }}>{title}</Typography>
      <Typography noWrap sx={{ fontSize: 12, color: faint }}>{sub}</Typography>
    </Box>
    {right}
  </Box>
)

export const Panes = ({ list, children }) => (
  <Box sx={{ display: 'flex', flexDirection: { xs: 'column', md: 'row' }, gap: 3, flex: 1, minHeight: 0 }}>
    <Box sx={{ width: { xs: '100%', md: 320 }, maxHeight: { xs: 220, md: 'none' }, flexShrink: 0, overflowY: 'auto', pr: 0.5 }}>{list}</Box>
    <Box sx={{ flex: 1, minWidth: 0, overflowY: { md: 'auto' }, display: 'flex', flexDirection: 'column' }}>{children}</Box>
  </Box>
)

const Evidence = ({ citations = [], words, player, onRemove, keys }) => (
  <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', lg: citations.length ? '1fr 1fr' : '1fr' }, gap: 2, mb: 2 }}>
    {citations.length > 0 && <ClipVideo cue={player.cue} sx={{ aspectRatio: '21/9' }} />}
    <Box sx={{ maxHeight: 300, overflowY: 'auto' }}>
      <Words words={words} />
      {citations.map((c, i) => <Citation key={i} c={c} onPlay={player.play} active={player.cue?.c === c} hotkey={keys && i < 9 ? i + 1 : null} onRemove={onRemove} />)}
    </Box>
  </Box>
)

const Detail = ({ s, onDone, context }) => {
  const st = useLore()
  useAll()
  const j = useJudge(s, onDone)
  const player = usePlayer()
  const b = subject(s)
  const cites = j.draft && s.type === 'new' ? j.draft.citations : s.body.citations || []
  React.useEffect(() => { player.show(cites[0]); setOpenId(s.id) }, [s.id]) // eslint-disable-line
  useKeys({ a: j.accept, e: j.edit, n: j.notyet, x: j.never, digit: (d) => cites[d - 1] && player.play(cites[d - 1]) })
  return (
    <>
      <Box sx={{ flex: 1 }}>
        <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', mb: 0.5, flexWrap: 'wrap' }}>
          <Typography variant="h6">{nameOf(s)}</Typography> <KindTag kind={b.kind} /> <TypeTag s={s} />
          {b.persons.length > 0 && <Typography sx={{ fontSize: 13, color: muted }}>about {b.persons.join(', ')}</Typography>}
        </Box>
        <Notes s={s} j={j} />
        <Evidence citations={cites} words={s.words} player={player} keys onRemove={j.draft && s.type === 'new' ? (c) => j.setDraft({ ...j.draft, citations: j.draft.citations.filter((x) => x !== c) }) : null} />
        {j.draft ? <EntryForm value={j.draft} onChange={j.setDraft} /> : (
          <Box sx={{ maxWidth: 820 }}>
            {s.type === 'change' ? <Changes s={s} picks={j.picks} setPick={j.setPick} sideBySide /> : (
              <>
                <Typography sx={{ fontSize: 15, color: 'white', mb: 1.5, textDecoration: s.type === 'remove' ? 'line-through' : 'none' }}>{b.explanation}</Typography>
                <Label>Spellings</Label><Spellings body={b} />
              </>
            )}
            <Label sx={{ mt: 1.5 }}>Why the agent suggests it</Label>
            <Typography sx={{ fontSize: 14, color: muted }}>{s.reason}</Typography>
            {context && context(s)}
          </Box>
        )}
      </Box>
      <Box sx={{ position: 'sticky', bottom: 0, bgcolor: '#001E3C', py: 1.5, mt: 2, display: 'flex', gap: 1, alignItems: 'center', flexWrap: 'wrap', borderTop: '1px solid #FFFFFF14' }}>
        <Button variant="contained" onClick={j.accept} disabled={Boolean(j.blocked)} sx={btn}>{acceptLabel(s, j.draft)}<Key>A</Key></Button>
        {s.type !== 'remove' && <Button onClick={j.edit} sx={btn}>{j.draft ? 'Drop edits' : 'Edit'}<Key>E</Key></Button>}
        <Box sx={{ width: 16 }} />
        <Button color="inherit" onClick={j.notyet} sx={btn}>Not yet<Key>N</Key></Button>
        <Button color="inherit" onClick={j.never} sx={btn}>Never<Key>X</Key></Button>
        {j.blocked && <Typography sx={{ fontSize: 13, color: '#FFDC48' }}>{j.blocked}</Typography>}
      </Box>
    </>
  )
}

export const byPerson = (st, list) => {
  const rank = (s) => { const i = st.persons.indexOf(subject(s).persons[0]); return i < 0 ? 99 : i }
  return [...list].sort((a, b) => rank(a) - rank(b))
}
export const Waiting = ({ grouped, initial, context }) => {
  const st = useLore()
  const list = grouped ? byPerson(st, waiting(st)) : waiting(st)
  const [kind, setKind] = React.useState(null)
  const [openId, setOpen] = React.useState(initial || null)
  const [marked, setMarked] = React.useState([])
  const [gone, setGone] = React.useState(null)
  const shown = list.filter((s) => !kind || subject(s).kind === kind)
  const at = Math.max(0, shown.findIndex((s) => s.id === openId))
  const s = shown[at]
  const go = (d) => shown[at + d] && setOpen(shown[at + d].id)
  useKeys({ j: () => go(1), k: () => go(-1), ArrowDown: () => go(1), ArrowUp: () => go(-1), u: undo })
  const done = (_, g) => { setGone(g); const next = shown[at + 1] || shown[at - 1]; setOpen(next?.id || null) }
  const live = marked.filter((id) => list.some((x) => x.id === id))
  const all = (v) => { live.forEach((id) => judge(id, v)); setMarked([]) }
  if (!list.length) return <EmptyBox action={st.history.length > 0 && <Button onClick={undo}>Undo the last one</Button>}>Nothing waits. The agent looks again tomorrow.</EmptyBox>
  return (
    <>
      {gone && <Alert severity="info" onClose={() => setGone(null)} sx={{ mb: 1 }}>{gone}</Alert>}
      <Panes list={
        <>
          <Box sx={{ display: 'flex', gap: 0.5, mb: 1, flexWrap: 'wrap' }}>
            {Object.entries(KINDS).map(([k, d]) => {
              const n = list.filter((x) => subject(x).kind === k).length
              return n > 0 && <Button key={k} size="small" color="inherit" onClick={() => setKind(kind === k ? null : k)} sx={{ ml: 0, minWidth: 0, bgcolor: kind === k ? '#FFFFFF26' : '#FFFFFF0D', fontSize: 12 }}>{d.label} {n}</Button>
            })}
          </Box>
          {live.length > 0 && (
            <Box sx={{ display: 'flex', gap: 0.5, alignItems: 'center', mb: 1, position: 'sticky', top: 0, bgcolor: '#0A1929', zIndex: 1, p: 1, borderRadius: '8px' }}>
              <Typography sx={{ fontSize: 13, flex: 1 }}>{live.length} marked</Typography>
              <Button size="small" onClick={() => all('accept')} sx={{ ml: 0 }}>Accept</Button>
              <Button size="small" color="inherit" onClick={() => all('notyet')} sx={{ ml: 0 }}>Not yet</Button>
              <Button size="small" color="inherit" onClick={() => all('never')} sx={{ ml: 0 }}>Never</Button>
            </Box>
          )}
          {shown.map((x, i) => (
            <React.Fragment key={x.id}>
            {grouped && subject(x).persons[0] !== (shown[i - 1] && subject(shown[i - 1]).persons[0]) | (grouped && i === 0) ? <Label sx={{ px: 1, mt: i ? 1.5 : 0, mb: 0 }}>{subject(x).persons[0] || 'The whole group'}</Label> : null}
            <Row open={x === s} onClick={() => setOpen(x.id)} kind={subject(x).kind} title={nameOf(x)}
              sub={[grouped ? null : subject(x).persons.join(', '), evidenceLine(st, x.body, x.words)].filter(Boolean).join(' · ')}
              right={(x.type !== 'new' || x.returned) && <TypeTag s={x} />}
              check={<Checkbox size="small" checked={live.includes(x.id)} onClick={(e) => e.stopPropagation()} onChange={() => setMarked(live.includes(x.id) ? live.filter((i) => i !== x.id) : [...live, x.id])} sx={checkboxSx} />} />
            </React.Fragment>
          ))}
        </>
      }>{s && <Detail key={s.id} s={s} onDone={done} context={context} />}</Panes>
    </>
  )
}

const EntryDetail = ({ entry, onSaved }) => {
  const [draft, setDraft] = React.useState(entry)
  const player = usePlayer()
  React.useEffect(() => { setDraft(entry); player.show(entry.citations[0]) }, [entry]) // eslint-disable-line
  const dirty = JSON.stringify(draft) !== JSON.stringify(entry)
  const fresh = freshCount(entry)
  return (
    <Box sx={{ maxWidth: 1100 }}>
      {entry.citations.length > 0 && <Evidence citations={entry.citations} words={entry.words} player={player} onRemove={(c) => removeCitation(entry.id, c)} />}
      {fresh > 0 && <Button size="small" sx={{ ml: 0, mb: 1 }} onClick={() => markSeen(entry.id)}>Mark {fresh} new as seen</Button>}
      <Box sx={{ maxWidth: 720 }}><EntryForm value={draft} onChange={setDraft} /></Box>
      <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', mt: 2, pb: 2 }}>
        <Button variant="contained" disabled={!dirty || Boolean(problem(draft))} onClick={() => onSaved(saveEntry(draft))} sx={btn}>Save</Button>
        {entry.id && <Button color="inherit" onClick={() => deleteEntry(entry)} sx={btn}>Delete</Button>}
        <Typography sx={{ fontSize: 12, color: faint }}>
          {dirty && problem(draft) ? problem(draft) : entry.id && `Last changed by ${entry.changedBy}, ${day(entry.changedAt)} · began ${entry.origin === 'hand' ? 'by hand' : 'as a suggestion'}`}
        </Typography>
      </Box>
    </Box>
  )
}

const Entries = () => {
  const st = useLore()
  const [q, setQ] = React.useState('')
  const [openId, setOpen] = React.useState(new URLSearchParams(window.location.search).get('entry'))
  const hit = (e) => JSON.stringify([e.name, e.explanation, e.spellings, e.misheard, e.persons]).toLowerCase().includes(q.toLowerCase())
  const list = st.entries.filter(hit)
  const open = openId === 'new' ? EMPTY : list.find((e) => e.id === openId) || list[0]
  const groups = [...st.persons, null].map((p) => [p, list.filter((e) => (p ? e.persons.includes(p) : !e.persons.length))]).filter(([, l]) => l.length)
  return (
    <Panes list={
      <>
        <Box sx={{ display: 'flex', gap: 1, mb: 1, pt: 0.5 }}>
          <TextField size="small" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} sx={{ ...inputSx, flex: 1 }} InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> }} />
          <Button startIcon={<AddIcon />} onClick={() => setOpen('new')} sx={btn}>Add</Button>
        </Box>
        {groups.map(([p, l]) => (
          <Box key={p || '-'} sx={{ mb: 1.5 }}>
            <Label sx={{ px: 1, mb: 0 }}>{p || 'Nobody in particular'}</Label>
            {l.map((e) => <Row key={e.id} open={e === open} onClick={() => setOpen(e.id)} kind={e.kind} title={e.name} sub={`${KINDS[e.kind].label} · ${clipCount(e.citations)} clips`} right={freshCount(e) > 0 && <Tag color="#3EE07F">{freshCount(e)} new</Tag>} />)}
          </Box>
        ))}
      </>
    }>{open ? <EntryDetail key={open.id || 'new'} entry={open} onSaved={setOpen} /> : <EmptyBox>No entries yet.</EmptyBox>}</Panes>
  )
}

export const Dismissed = () => {
  const st = useLore()
  const list = dismissed(st)
  if (!list.length) return <EmptyBox>Nothing dismissed.</EmptyBox>
  return (
    <Box sx={{ overflowY: 'auto', maxWidth: 900 }}>
      {[['notyet', 'Not yet', 'Come back with later evidence.'], ['never', 'Never', 'Stay away, also when the agent finds more.']].map(([k, title, hint]) => (
        <Box key={k} sx={{ mb: 3 }}>
          <Typography sx={{ fontWeight: 700 }}>{title}</Typography>
          <Typography sx={{ fontSize: 13, color: faint, mb: 1 }}>{hint}</Typography>
          {list.filter((s) => s.state === k).map((s) => (
            <Box key={s.id} sx={{ display: 'flex', gap: 1, alignItems: 'center', py: 0.75, borderTop: '1px solid #FFFFFF14' }}>
              <KindTag kind={subject(s).kind} />
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <Typography noWrap sx={{ fontSize: 14, fontWeight: 600 }}>{nameOf(s)}</Typography>
                <Typography noWrap sx={{ fontSize: 12, color: faint }}>{s.deletedEntry ? 'Entry deleted' : 'Dismissed'} by {s.judgedBy}, {day(s.judged)} · {subject(s).explanation}</Typography>
              </Box>
              <Button size="small" onClick={() => takeBack(s.id)} sx={{ ml: 0 }}>Take back</Button>
              {!s.deletedEntry && <Button size="small" onClick={() => judge(s.id, 'accept')} sx={{ ml: 0 }}>Accept</Button>}
            </Box>
          ))}
        </Box>
      ))}
    </Box>
  )
}

export default function VariantA() {
  const st = useLore()
  const [tab, setTab] = React.useState(new URLSearchParams(window.location.search).get('entry') ? 'entries' : 'waiting')
  const last = st.history[st.history.length - 1]
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 100px)' }}>
      <Box sx={{ display: 'flex', gap: 2, alignItems: 'center', mb: 2, flexWrap: 'wrap' }}>
        <ToggleButtonGroup exclusive size="small" value={tab} onChange={(_, v) => v && setTab(v)}>
          <ToggleButton value="waiting" sx={{ px: 2 }}>Suggestions {waiting(st).length}</ToggleButton>
          <ToggleButton value="entries" sx={{ px: 2 }}>Entries {st.entries.length}</ToggleButton>
          <ToggleButton value="dismissed" sx={{ px: 2 }}>Dismissed {dismissed(st).length}</ToggleButton>
        </ToggleButtonGroup>
        {last && <Button size="small" onClick={undo} sx={{ ml: 0 }}>Undo "{last.label}"<Key>U</Key></Button>}
        <Typography sx={{ fontSize: 12, color: faint, ml: 'auto' }}>Every reader gets {noteLength(st).toLocaleString('en-US')} characters of lore</Typography>
      </Box>
      {tab === 'waiting' && <Waiting />}
      {tab === 'entries' && <Entries />}
      {tab === 'dismissed' && <Dismissed />}
    </Box>
  )
}
