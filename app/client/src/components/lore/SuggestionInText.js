import React from 'react'
import { Box, Collapse, IconButton, Tooltip, Typography } from '@mui/material'
import CheckIcon from '@mui/icons-material/Check'
import CloseIcon from '@mui/icons-material/Close'
import EditIcon from '@mui/icons-material/Edit'
import ScheduleIcon from '@mui/icons-material/Schedule'
import { evidenceText } from './loreModel'
import { openParts, PART_LABELS, partText, typeOf } from './suggestionModel'
import { ClipCitations, faint, HumanWords, link, muted, Saving, Spellings } from './LoreParts'
import { EntryForm } from './EntryForm'
import { Blocked, Changes, Notes, Reason, TextLink } from './SuggestionParts'
import { entryAnchor } from './LoreEntry'

const Tool = ({ title, icon: Icon, color, saving, ...props }) => (
  <Tooltip title={title}>
    <span>
      <IconButton size="small" aria-label={title} sx={{ color, bgcolor: '#FFFFFF0D' }} {...props}><Saving on={saving}><Icon sx={{ fontSize: 18 }} /></Saving></IconButton>
    </span>
  </Tooltip>
)

// The changed parts in the running text: what goes struck through, what comes after it.
const Inline = ({ s, persons }) =>
  openParts(s).map((part) => (
    <Typography key={part} data-testid="lore-change" component="div" sx={{ fontSize: 15, lineHeight: 1.55, overflowWrap: 'anywhere' }}>
      {part !== 'explanation' && <Box component="span" sx={{ fontSize: 12, color: faint }}>{PART_LABELS[part]}: </Box>}
      <Box component="del" sx={{ color: '#FF99A2' }}>{partText(part, s.now[part], persons)}</Box>{' '}
      <Box component="ins" sx={{ color: '#6AE79C', textDecoration: 'none' }}>{partText(part, s.parts[part], persons)}</Box>
    </Typography>
  ))

// A suggestion in a Person's text, where it would land, to be judged right there.
const SuggestionInText = ({ s, controls, onSeen, persons, player, marked, onReview, onOther }) => {
  const [open, setOpen] = React.useState(false)
  const { card } = controls
  const { color } = typeOf(s)
  const editing = Boolean(card.draft)
  React.useEffect(() => onSeen(s), [s, onSeen])
  return (
    <Box
      id={entryAnchor(s.id)} data-testid="suggestion-in-text"
      sx={{ my: 1, px: 1.5, py: 1.25, bgcolor: `${color}14`, border: `1px dashed ${color}80`, borderRadius: '10px', outline: marked ? '2px solid #3399FF' : 'none' }}
    >
      <Notes s={s} controls={controls} onOpen={onOther} />
      <Box sx={{ display: 'flex', flexDirection: { xs: 'column', sm: 'row' }, gap: 1.5, alignItems: 'flex-start' }}>
        <Box sx={{ flex: 1, minWidth: 0, width: '100%' }}>
          {s.type === 'change' && (editing || s.choose.length > 0) && (
            <Changes s={s} persons={persons} picks={card.picks} onPick={controls.pick} {...(editing && { parts: s.choose })} />
          )}
          {editing && <EntryForm value={card.draft} onChange={controls.setDraft} persons={persons} />}
          {!editing && s.type === 'change' && !s.choose.length && <Inline s={s} persons={persons} />}
          {!editing && s.type !== 'change' && (
            <Typography component="div" sx={{ fontSize: 15, lineHeight: 1.55, whiteSpace: 'pre-line', overflowWrap: 'anywhere' }}>
              {s.type === 'new' ? <><b>{s.name}.</b> {s.explanation}</> : <><b>Remove this entry.</b> {s.reason}</>}
            </Typography>
          )}
          <Box sx={{ display: 'flex', columnGap: 2, flexWrap: 'wrap', mt: 0.25, fontSize: 13 }}>
            {!s.same_as || s.clips.length + s.words.length > 0 ? <TextLink aria-expanded={open} onClick={() => setOpen(!open)}>{evidenceText(s)}</TextLink> : null}
            <TextLink onClick={() => onReview(s.id)}>Open among the suggestions</TextLink>
          </Box>
          <Collapse in={open || editing} unmountOnExit>
            <Box sx={{ pt: 1 }}>
              {!editing && s.type === 'new' && <Spellings spellings={s.spellings} misheard={s.misheard} />}
              {s.type !== 'removal' && <Reason s={s} />}
              <Box sx={{ mt: 1 }}>
                <HumanWords words={s.words} onPlay={player.play} playing={player.cue} />
                {s.clips.map((clip) => (
                  <ClipCitations
                    key={clip.video_id} clip={clip} onPlay={player.play} playing={player.cue}
                    onStrike={editing ? controls.strike : null} struck={card.without.includes(clip.video_id)}
                  />
                ))}
              </Box>
            </Box>
          </Collapse>
          <Blocked controls={controls} />
        </Box>
        <Box sx={{ display: 'flex', gap: 0.5, flexShrink: 0 }}>
          <Tool title={controls.acceptLabel} icon={CheckIcon} color="#3EE07F" onClick={controls.accept} disabled={Boolean(controls.blocked)} saving={controls.saving === 'accept'} />
          {s.type !== 'removal' && <Tool title={editing ? 'Drop edits' : 'Edit before accepting'} icon={EditIcon} color={link} onClick={controls.edit} />}
          <Tool title="Not yet: may come back with later evidence" icon={ScheduleIcon} color={muted} onClick={controls.notYet} saving={controls.saving === 'not_yet'} />
          <Tool title="Never" icon={CloseIcon} color={muted} onClick={controls.never} saving={controls.saving === 'never'} />
        </Box>
      </Box>
    </Box>
  )
}

export default SuggestionInText
