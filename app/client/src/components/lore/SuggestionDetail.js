import React from 'react'
import { Box, Button, Typography } from '@mui/material'
import { cueOfWords, KINDS, lorePages, playFrom, WHOLE_GROUP } from './loreModel'
import { btn, ClipCitations, faint, HumanWords, Key, KindTag, Label, muted, plainButton, Saving, Spellings, TypeTag } from './LoreParts'
import { ClipVideo, useClipCue } from './LorePlayer'
import { EntryForm, GAG_SPELLINGS_HINT } from './EntryForm'
import { Blocked, Changes, Notes, Reason, TextLink } from './SuggestionParts'
import { useKeys } from './loreKeys'

// The clips a suggestion cites and the words it quotes, the player beside them.
const Evidence = ({ s, controls, player }) => {
  let next = 1 // the number key of a clip's first quote
  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: s.clips.length || s.words.some(cueOfWords) ? 'repeat(2, minmax(0, 1fr))' : 'minmax(0, 1fr)' }, gap: 2, mb: 2 }}>
      {player.cue && <ClipVideo cue={player.cue} sx={{ maxHeight: 300 }} />}
      <Box sx={{ maxHeight: { lg: 300 }, overflowY: 'auto' }}>
        {s.type === 'removal' && !s.same_as && <Label>What contradicts it</Label>}
        <HumanWords words={s.words} onPlay={player.play} playing={player.cue} />
        {s.clips.map((clip) => {
          const firstKey = next
          next += clip.citations.length
          return (
            <ClipCitations
              key={clip.video_id} clip={clip} onPlay={player.play} playing={player.cue} firstKey={firstKey}
              onStrike={controls.card.draft ? controls.strike : null} struck={controls.card.without.includes(clip.video_id)}
            />
          )
        })}
      </Box>
    </Box>
  )
}

// What is known already about whom the suggestion is about, each leading to its entry.
const Known = ({ s, lore, onOpen }) => {
  const keys = s.persons.length ? s.persons.map((p) => p.id) : [WHOLE_GROUP]
  return lorePages(lore.entries, lore.persons)
    .filter((page) => keys.includes(page.key))
    .map((page) => (
      <Box key={page.key} sx={{ mt: 2 }}>
        <Label>Already known about {page.key === WHOLE_GROUP ? 'the whole group' : page.title}</Label>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
          {page.entries.map((e) => (
            <Box
              key={e.id} component="button" type="button" title={e.explanation} onClick={() => onOpen(e, page.key)}
              sx={{ ...plainButton, fontSize: 13, px: 1, py: 0.25, borderRadius: '6px', bgcolor: `${KINDS[e.kind].color}1F`, '&:hover': { bgcolor: `${KINDS[e.kind].color}40` } }}
            >
              {e.name}
            </Box>
          ))}
          {!page.entries.length && <Typography sx={{ fontSize: 13, color: faint }}>Nothing yet</Typography>}
        </Box>
      </Box>
    ))
}

const Suggested = ({ s }) => (
  <>
    <Typography sx={{ fontSize: 15, color: 'white', mb: 1.5, whiteSpace: 'pre-line', overflowWrap: 'anywhere', textDecoration: s.type === 'removal' ? 'line-through' : 'none' }}>{s.explanation}</Typography>
    {s.spellings.length + s.misheard.length > 0 && (
      <>
        <Label>Spellings</Label>
        <Spellings spellings={s.spellings} misheard={s.misheard} />
        {s.type === 'new' && s.kind === 'gag' && <Typography sx={{ fontSize: 12, color: faint, mt: 0.5 }}>{GAG_SPELLINGS_HINT}</Typography>}
      </>
    )}
  </>
)

// The suggestion that is open in the inbox. `onOpen(entry, pageKey)` leads to an entry, `onOther`
// to the entry or suggestion a note names. Keys: the letters on the buttons, 1 to 9 for the quotes.
const SuggestionDetail = ({ s, controls, lore, onOpen, onOther }) => {
  const player = useClipCue()
  const top = React.useRef(null)
  const form = React.useRef(null)
  const texts = React.useRef(null)
  const { card } = controls
  const quotes = s.clips.flatMap((clip) => clip.citations.map((citation) => ({ clip, citation })))
  const canPlay = ({ clip, citation }) => playFrom(citation, clip.trim) !== null

  // The first quote stands ready, else the clip a human wrote about, also when the first clip comes
  // while this is open.
  const ready = quotes.find(canPlay) || quotes[0] || s.words.map(cueOfWords).find(Boolean)
  React.useEffect(() => {
    if (ready) player.show(ready.clip, ready.citation)
  }, [Boolean(ready), quotes.length > 0]) // eslint-disable-line react-hooks/exhaustive-deps

  // The one before may have been scrolled down.
  React.useEffect(() => {
    const box = top.current.getBoundingClientRect()
    if (box.top < 0 || top.current.closest('[data-pane]').scrollTop > 0) top.current.scrollIntoView({ block: 'start' })
  }, [])

  // From here Tab goes into the form, and the letters are still keys. On a phone it starts below the
  // player and the quotes.
  const editing = Boolean(card.draft)
  React.useEffect(() => {
    if (!editing) return
    form.current.focus({ preventScroll: true })
    const { top: y } = texts.current.getBoundingClientRect()
    if (y < 0 || y > window.innerHeight * 0.6) texts.current.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }, [editing])

  const playQuote = (n) => {
    const quote = quotes[n - 1]
    if (quote && canPlay(quote)) player.play(quote.clip, quote.citation)
  }
  useKeys({ a: controls.accept, e: controls.edit, n: controls.notYet, x: controls.never, digit: playQuote })

  const picking = s.type === 'change' && (editing ? s.choose : undefined)
  const changes = s.type === 'change' && <Changes s={s} persons={lore.persons} picks={card.picks} onPick={controls.pick} sideBySide {...(picking && { parts: picking })} />
  return (
    <Box ref={top} data-testid="suggestion" data-id={s.id} sx={{ display: 'flex', flexDirection: 'column', minHeight: { lg: '100%' }, pl: { lg: 1 }, pr: { lg: 2 } }}>
      <Box sx={{ flex: 1 }}>
        <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', mb: 1, flexWrap: 'wrap' }}>
          <Typography variant="h6" component="h2" sx={{ overflowWrap: 'anywhere', minWidth: 0 }}>{s.name}</Typography>
          <KindTag kind={s.kind} /> <TypeTag s={s} />
          {s.persons.length > 0 && <Typography sx={{ fontSize: 13, color: muted }}>about {s.persons.map((p) => p.name).join(', ')}</Typography>}
          {s.current && <TextLink onClick={() => onOpen(s.current)} sx={{ fontSize: 13 }}>Open entry</TextLink>}
        </Box>
        <Notes s={s} controls={controls} onOpen={onOther} />
        {(quotes.length > 0 || s.words.length > 0) && <Evidence s={s} controls={controls} player={player} />}
        <Box ref={texts} sx={{ maxWidth: 820, scrollMarginTop: { xs: 72, lg: 8 } }}>
          {changes || (!editing && <Suggested s={s} />)}
          {editing && (
            <Box ref={form} tabIndex={-1} role="group" aria-label="Edit before accepting" sx={{ outline: 'none', pt: 1 }}>
              <EntryForm value={card.draft} onChange={controls.setDraft} persons={lore.persons} />
            </Box>
          )}
          <Reason s={s} />
          <Known s={s} lore={lore} onOpen={onOpen} />
        </Box>
      </Box>
      <Box sx={{ position: 'sticky', bottom: 0, zIndex: 2, bgcolor: 'background.default', py: 1.5, mt: 2, display: 'flex', gap: 1, alignItems: 'center', flexWrap: 'wrap', borderTop: '1px solid #FFFFFF14' }}>
        <Button variant="contained" onClick={controls.accept} disabled={Boolean(controls.blocked)} sx={btn}><Saving on={controls.saving === 'accept'}>{controls.acceptLabel}<Key>A</Key></Saving></Button>
        {s.type !== 'removal' && <Button onClick={controls.edit} sx={btn}>{editing ? 'Drop edits' : 'Edit'}<Key>E</Key></Button>}
        <Box sx={{ width: { xs: 0, sm: 16 } }} />
        <Button color="inherit" onClick={controls.notYet} sx={btn}><Saving on={controls.saving === 'not_yet'}>Not yet<Key>N</Key></Saving></Button>
        <Button color="inherit" onClick={controls.never} sx={btn}><Saving on={controls.saving === 'never'}>Never<Key>X</Key></Saving></Button>
        <Blocked controls={controls} />
      </Box>
    </Box>
  )
}

export default SuggestionDetail
