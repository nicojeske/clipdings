import React from 'react'
import { Box, Button, Collapse, IconButton, Tooltip, Typography } from '@mui/material'
import EditIcon from '@mui/icons-material/Edit'
import { personName } from '../enrichment/clipContextFormat'
import { editOn, evidenceText, lastChangeText, newClipIds, newEdit, originText } from './loreModel'
import { btn, ClipCitations, Confirm, danger, faint, HumanWords, NEW_COLOR, plainButton, Spellings, Tag } from './LoreParts'
import { EntryEditor } from './EntryForm'
import { Newer } from './SuggestionParts'

export const entryAnchor = (id) => `lore-${id}`

// An entry in a Person's text. `target` {clips} when it is the one that was asked for: it is
// marked, and with `clips` opened too. `kept`: the edit (loreModel.js)
// while it is edited, which the page keeps.
// `children` stand below it.
const LoreEntry = ({ entry, persons, target, kept, setEdit, onSaved, player, actions, children }) => {
  const [open, setOpen] = React.useState(false)
  const [deleting, setDeleting] = React.useState(false)
  const fresh = newClipIds(entry).length
  const edit = kept && editOn(entry, kept)

  React.useEffect(() => {
    if (target?.clips) setOpen(true)
  }, [target])

  const toggle = () => {
    setOpen(!open)
    if (open && fresh) actions.markSeen(entry)
  }
  const stopEditing = () => {
    setEdit(null)
    setDeleting(false)
  }
  const save = async () => {
    const saved = await actions.edit(entry, edit)
    if (saved) {
      stopEditing()
      onSaved(saved)
    }
    return saved
  }
  const remove = async () => (await actions.remove(entry)) && stopEditing()
  const removeClip = async (clip) => {
    if ((await actions.removeClip(entry, clip.video_id)) && player.cue?.clip.video_id === clip.video_id) player.stop()
  }

  if (edit)
    return (
      <Box id={entryAnchor(entry.id)}>
        <EntryEditor
          draft={edit.draft} onChange={(draft) => setEdit({ ...edit, draft })} persons={persons} onCancel={stopEditing}
          onSave={save}
          newer={edit.newer && (
            <Newer
              text={`${personName(entry.last_change.by) || 'Somebody'} changed this entry while you had it open.`}
              thing={entry} parts={edit.newer} onClose={() => setEdit({ ...edit, newer: null })}
            />
          )}
        >
          {deleting ? (
            <Box sx={{ width: '100%' }}>
              <Confirm yes="Delete entry" onYes={remove} onNo={() => setDeleting(false)}>Delete this entry? The agent won&apos;t suggest it again. You can take it back under Dismissed.</Confirm>
            </Box>
          ) : (
            <Button color="inherit" onClick={() => setDeleting(true)} sx={{ ...btn, ml: 'auto', color: danger }}>Delete</Button>
          )}
        </EntryEditor>
      </Box>
    )

  return (
    <Box
      id={entryAnchor(entry.id)} data-testid="lore-entry"
      sx={{ py: 1, px: 1, mx: -1, borderRadius: '8px', bgcolor: target ? '#3399FF1F' : 'transparent', '&:hover .tools, &:focus-within .tools': { opacity: 1 } }}
    >
      <Box sx={{ display: 'flex', gap: 1, alignItems: 'baseline' }}>
        <Typography component="div" sx={{ fontSize: 15, flex: 1, minWidth: 0, lineHeight: 1.55, color: '#FFFFFFD9', whiteSpace: 'pre-line', overflowWrap: 'anywhere' }}>
          <Box component="b" sx={{ color: 'white' }}>{entry.name}.</Box> {entry.explanation}{' '}
          <Box component="button" type="button" aria-expanded={open} onClick={toggle} sx={{ ...plainButton, fontSize: 13, color: '#66B2FF', whiteSpace: 'nowrap' }}>
            {evidenceText(entry)}{fresh > 0 && <> <Tag color={NEW_COLOR}>{fresh} new</Tag></>}
          </Box>
        </Typography>
        <Tooltip title={`Edit. ${lastChangeText(entry)}`}>
          <IconButton className="tools" size="small" aria-label={`Edit ${entry.name}`} onClick={() => setEdit(newEdit(entry))} sx={{ opacity: { xs: 1, md: 0 } }}>
            <EditIcon sx={{ fontSize: 16 }} />
          </IconButton>
        </Tooltip>
      </Box>
      <Collapse in={open} unmountOnExit>
        <Box sx={{ mt: 1 }}>
          <Spellings spellings={entry.spellings} misheard={entry.misheard} />
          <Box sx={{ mt: 1 }}>
            <HumanWords words={entry.words} onPlay={player.play} playing={player.cue} />
            {entry.clips.map((clip) => (
              <ClipCitations key={clip.video_id} clip={clip} onPlay={player.play} playing={player.cue} onRemove={entry.kind === 'gag' ? removeClip : null} />
            ))}
          </Box>
          <Typography sx={{ fontSize: 12, color: faint, mt: 0.5 }}>{originText(entry)}</Typography>
        </Box>
      </Collapse>
      {children}
    </Box>
  )
}

export default LoreEntry
