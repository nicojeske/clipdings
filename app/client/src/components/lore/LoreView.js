import React from 'react'
import { Box, Button, InputAdornment, TextField, Typography } from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import SearchIcon from '@mui/icons-material/Search'
import { inputSx } from '../../common/modalStyles'
import { emptyDraft, homeOf, isAbout, KINDS, lorePages, newClipIds, searchPages, sections, startPage } from './loreModel'
import { btn, faint, muted, NEW_COLOR, plainButton, Tag } from './LoreParts'
import { EntryEditor } from './EntryForm'
import LoreEntry, { entryAnchor } from './LoreEntry'
import { FloatingPlayer, useClipCue } from './LorePlayer'

// A list on the left and what is open on the right, each scrolling by itself; one above the other
// where there is no room for both.
export const Panes = ({ list, children }) => (
  <Box sx={{ display: 'flex', flexDirection: { xs: 'column', lg: 'row' }, gap: 3, flex: 1, minHeight: 0 }}>
    <Box sx={{ width: { xs: '100%', lg: 300 }, maxHeight: { xs: 280, lg: 'none' }, flexShrink: 0, overflowY: 'auto', pr: 0.5, borderBottom: { xs: '1px solid #FFFFFF1A', lg: 0 } }}>{list}</Box>
    <Box sx={{ flex: 1, minWidth: 0, overflowY: { lg: 'auto' } }}>{children}</Box>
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
  </Row>
)

// A Person's table of contents, by kind.
const Contents = ({ page, onOpen }) => (
  <Box sx={{ my: 0.5 }}>
    {sections(page.entries).flatMap((s) => s.entries).map((e) => {
      const fresh = newClipIds(e).length
      return (
        <Row key={e.id} onClick={() => onOpen(e)} sx={{ pl: 2, pr: 1, py: 0.5, borderRadius: '6px', '&:hover': { bgcolor: '#FFFFFF0D' } }}>
          <Box component="span" sx={{ width: 7, height: 7, borderRadius: '50%', flexShrink: 0, bgcolor: KINDS[e.kind].color }} />
          <Typography component="span" noWrap sx={{ fontSize: 13, color: muted, flex: 1 }}>{e.name}</Typography>
          {fresh > 0 && <Tag color={NEW_COLOR}>{fresh} new</Tag>}
        </Row>
      )
    })}
  </Box>
)

// The lore as text, one Person per page. `page` is the open one's key (null: the first with
// entries); `target` {id, clips} the entry that was asked for. Both are the caller's, who gets
// openPage(key) and openEntry(entry, pageKey) calls.
const LoreView = ({ lore, actions, page: pageKey, target, openPage, openEntry }) => {
  const player = useClipCue()
  const [query, setQuery] = React.useState('')
  const [adding, setAdding] = React.useState(null)
  const [drafts, setDrafts] = React.useState({}) // by entry id, so that a look at another Person loses nothing

  const pages = lorePages(lore.entries, lore.persons).map((p) => ({ ...p, total: p.entries.length }))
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
                  {(isOpen || found) && <Contents page={p} onOpen={(e) => goTo(e, p.key)} />}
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
          <Typography component="h2" sx={{ fontSize: 28, fontWeight: 800, letterSpacing: '-0.02em', overflowWrap: 'anywhere' }}>{open.title}</Typography>
          {sections(open.entries).map((s) => (
            <Box key={s.kind} component="section" sx={{ mt: 2 }}>
              <Typography component="h3" sx={{ fontSize: 13, fontWeight: 700, color: s.color }}>{s.title}</Typography>
              {s.entries.map((e) => (
                <LoreEntry
                  key={e.id} entry={e} persons={lore.persons} player={player} actions={actions}
                  target={target?.id === e.id ? target : null}
                  draft={drafts[e.id]} setDraft={(d) => setDrafts((all) => ({ ...all, [e.id]: d }))}
                  onSaved={(saved) => !isAbout(open.key)(saved) && goTo(saved, homeOf(saved))}
                />
              ))}
            </Box>
          ))}
          {!open.entries.length && <Typography sx={{ color: faint, fontSize: 15, mt: 2 }}>No lore here yet.</Typography>}
        </Box>
      </Panes>
      <FloatingPlayer cue={player.cue} onClose={player.stop} />
    </>
  )
}

export default LoreView
