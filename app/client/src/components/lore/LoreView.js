import React from 'react'
import { Box, Button, InputAdornment, TextField, Typography } from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import SearchIcon from '@mui/icons-material/Search'
import { inputSx } from '../../common/modalStyles'
import { emptyDraft, homeOf, isAbout, KINDS, lorePages, newClipIds, searchPages, sections, startPage } from './loreModel'
import { isWaiting } from './suggestionModel'
import { btn, faint, link, muted, NEW_COLOR, plainButton, Tag, TypeTag } from './LoreParts'
import { EntryEditor } from './EntryForm'
import LoreEntry, { entryAnchor } from './LoreEntry'
import SuggestionInText from './SuggestionInText'
import { FloatingPlayer, useClipCue } from './LorePlayer'

// A list on the left and what is open on the right, each scrolling by itself; one above the other
// where there is no room for both.
export const Panes = ({ list, children }) => (
  <Box sx={{ display: 'flex', flexDirection: { xs: 'column', lg: 'row' }, gap: 3, flex: 1, minHeight: 0 }}>
    <Box data-list sx={{ width: { xs: '100%', lg: 300 }, maxHeight: { xs: 280, lg: 'none' }, flexShrink: 0, overflowY: 'auto', pr: 0.5, borderBottom: { xs: '1px solid #FFFFFF1A', lg: 0 } }}>{list}</Box>
    <Box data-pane sx={{ flex: 1, minWidth: 0, overflowY: { lg: 'auto' } }}>{children}</Box>
  </Box>
)

const Row = ({ onClick, sx, children, ...props }) => (
  <Box component="button" type="button" onClick={onClick} sx={{ ...plainButton, display: 'flex', alignItems: 'center', gap: 1, width: '100%', ...sx }} {...props}>
    {children}
  </Box>
)

const PersonRow = ({ page, open, onClick }) => (
  <Row
    onClick={onClick} aria-current={open ? 'page' : undefined}
    sx={{ px: 1, py: 0.75, borderRadius: '8px', bgcolor: open ? '#3399FF26' : 'transparent', '&:hover': { bgcolor: open ? '#3399FF26' : '#FFFFFF0D' } }}
  >
    <Typography component="span" noWrap sx={{ fontSize: 15, fontWeight: 700, flex: 1 }}>{page.title}</Typography>
    <Typography component="span" sx={{ fontSize: 12, color: faint }}>{page.total}</Typography>
    {page.waits > 0 && <Tag color={link}>{page.waits} waiting</Tag>}
  </Row>
)

const Line = ({ thing, onClick, children }) => (
  <Row onClick={onClick} sx={{ pl: 2, pr: 1, py: 0.5, borderRadius: '6px', '&:hover': { bgcolor: '#FFFFFF0D' } }}>
    <Box component="span" sx={{ width: 7, height: 7, borderRadius: '50%', flexShrink: 0, bgcolor: KINDS[thing.kind].color }} />
    <Typography component="span" noWrap sx={{ fontSize: 13, color: muted, flex: 1 }}>{thing.name}</Typography>
    {children}
  </Row>
)

// A Person's table of contents, by kind: the entries, then what waits to become one.
// `changeOf(entry)` is what waits for an entry.
const Contents = ({ page, changeOf, onOpen }) => (
  <Box sx={{ my: 0.5 }}>
    {sections(page.entries, page.waiting).flatMap((section) => [
      ...section.entries.map((e) => {
        const fresh = newClipIds(e).length
        const change = changeOf(e)
        return (
          <Line key={e.id} thing={e} onClick={() => onOpen(e)}>
            {change ? <TypeTag s={change} /> : fresh > 0 && <Tag color={NEW_COLOR}>{fresh} new</Tag>}
          </Line>
        )
      }),
      ...section.waiting.map((s) => <Line key={s.id} thing={s} onClick={() => onOpen(s)}><TypeTag s={s} /></Line>),
    ])}
  </Box>
)

// The lore as text, one Person per page. `page` is the open one's key (null: the first with
// entries); `target` {id, clips} the entry that was asked for. Both are the caller's, who gets
// openPage(key) and openEntry(entry, pageKey) calls. `editing` {adding: draft, edits: {entry id: edit}} is
// too, with `setEditing`, so that nothing is lost while another view or Person is open.
// What waits stands where it would land. `onReview(id)` opens one among the suggestions, `onOther`
// the entry or suggestion a note names.
const LoreView = ({ lore, actions, judging, page: pageKey, target, openPage, openEntry, editing: { adding, edits }, setEditing, onReview, onOther }) => {
  const player = useClipCue()
  const [query, setQuery] = React.useState('')
  const setAdding = (draft) => setEditing((all) => ({ ...all, adding: draft }))
  const setEdit = (id, edit) => setEditing((all) => ({ ...all, edits: { ...all.edits, [id]: edit } }))

  const waiting = lore.suggestions.filter(isWaiting)
  const changeOf = (entry) => waiting.find((s) => s.current?.id === entry.id)
  const pages = lorePages(lore.entries, lore.persons, waiting).map((p) => ({ ...p, total: p.entries.length, waits: p.waiting.length }))
  const open = pages.find((p) => p.key === pageKey) || startPage(pages)
  const found = searchPages(pages, query)
  const goTo = (entry, key) => {
    setQuery('')
    openEntry(entry, key)
  }

  React.useEffect(() => {
    if (target) document.getElementById(entryAnchor(target.id))?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  }, [target, open.key])

  const startAdding = () => setAdding(adding || emptyDraft(lore.persons.find((p) => p.id === open.key)))
  const saveNew = async () => {
    const entry = await actions.add(adding)
    if (entry) {
      setAdding(null)
      goTo(entry, isAbout(open.key)(entry) ? open.key : homeOf(entry))
    }
    return entry
  }

  const inText = (s) =>
    s && <SuggestionInText key={s.id} s={s} controls={judging.controlsOf(s)} onSeen={judging.open} persons={lore.persons} player={player} marked={target?.id === s.id} onReview={onReview} onOther={onOther} />

  return (
    <>
      <Panes
        list={
          <>
            <Box sx={{ display: 'flex', gap: 1, mb: 1, position: 'sticky', top: 0, zIndex: 1, bgcolor: 'background.default', py: 0.5 }}>
              <TextField
                size="small" placeholder="Search all lore" value={query} onChange={(e) => setQuery(e.target.value)} sx={{ ...inputSx, flex: 1 }}
                inputProps={{ 'aria-label': 'Search all lore' }}
                InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> }}
              />
              <Button startIcon={<AddIcon />} onClick={startAdding} sx={btn}>Add</Button>
            </Box>
            {(found || pages).map((p) => {
              const isOpen = !found && p.key === open.key
              return (
                <Box key={p.key} sx={{ mb: 0.5 }}>
                  <PersonRow page={p} open={isOpen} onClick={() => { setQuery(''); openPage(p.key) }} />
                  {(isOpen || found) && <Contents page={p} changeOf={changeOf} onOpen={(e) => goTo(e, p.key)} />}
                </Box>
              )
            })}
            {found && !found.length && <Typography sx={{ color: faint, fontSize: 14, p: 1 }}>Nothing found.</Typography>}
          </>
        }
      >
        <Box sx={{ maxWidth: 820, pl: 1, pr: 2, pb: player.cue ? 45 : 6 }}>
          {adding && (
            <Box sx={{ mb: 3 }}>
              <EntryEditor draft={adding} onChange={setAdding} persons={lore.persons} onSave={saveNew} onCancel={() => setAdding(null)} />
            </Box>
          )}
          <Box sx={{ display: 'flex', alignItems: 'baseline', columnGap: 2, flexWrap: 'wrap' }}>
            <Typography component="h2" sx={{ fontSize: 28, fontWeight: 800, letterSpacing: '-0.02em', overflowWrap: 'anywhere' }}>{open.title}</Typography>
            {open.waits > 0 && (
              <Button size="small" onClick={() => onReview(open.waiting[0].id)} sx={{ ml: 0 }}>Open {open.waits} waiting among the suggestions</Button>
            )}
          </Box>
          {sections(open.entries, open.waiting).map((s) => (
            <Box key={s.kind} component="section" sx={{ mt: 2 }}>
              <Typography component="h3" sx={{ fontSize: 13, fontWeight: 700, color: s.color }}>{s.title}</Typography>
              {s.entries.map((e) => (
                <LoreEntry
                  key={e.id} entry={e} persons={lore.persons} player={player} actions={actions}
                  target={target?.id === e.id ? target : null}
                  kept={edits[e.id]} setEdit={(edit) => setEdit(e.id, edit)}
                  onSaved={(saved) => !isAbout(open.key)(saved) && goTo(saved, homeOf(saved))}
                >
                  {inText(changeOf(e))}
                </LoreEntry>
              ))}
              {s.waiting.map(inText)}
            </Box>
          ))}
          {!open.entries.length && !open.waits && <Typography sx={{ color: faint, fontSize: 15, mt: 2 }}>No lore here yet.</Typography>}
        </Box>
      </Panes>
      <FloatingPlayer cue={player.cue} onClose={player.stop} />
    </>
  )
}

export default LoreView
