import React from 'react'
import { Box, Button, Typography } from '@mui/material'
import SpeakerControl from './SpeakerControl'
import { useClipPlayer, usePlayheadSource } from './clipSeek'
import {
  buildOffsets,
  currentWordsByTurn,
  estimateHeight,
  groupTurns,
  speakerName,
  TURN_BAR_PX,
  TURN_GAP_PX,
  TURN_INDENT_PX,
  visibleRange,
} from './clipTranscript'
import { followedTurn, overlapIndexes } from './crosstalk'
import { speakerColour } from './speakerStyle'

const VIEWPORT_PX = 360
const SCROLL_KEYS = new Set(['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '])

// `over` is the name of the Speaker this turn runs over (Crosstalk), or null.
const Turn = React.memo(function Turn({ index, turn, name, over, speaker, current, canSeek, seek, speakerOpen, onToggleSpeaker, control }) {
  return (
    <Box data-index={index} data-testid="transcript-turn" sx={{ pb: 1.25 }}>
      <Box
        data-over={over !== null || undefined}
        style={{ borderLeft: `${TURN_BAR_PX}px solid ${speakerColour(turn.speaker)}`, paddingLeft: TURN_GAP_PX, marginLeft: over !== null ? TURN_INDENT_PX : 0 }}
      >
        <Typography
          component="button"
          type="button"
          onClick={() => onToggleSpeaker(turn.speaker)}
          data-testid="transcript-speaker"
          sx={{
            all: 'unset',
            fontFamily: 'inherit', // `all: unset` drops the font to the browser's serif default
            cursor: 'pointer',
            fontSize: 12,
            fontWeight: 600,
            color: speaker && speaker.status === 'confirmed' ? 'primary.light' : '#FFFFFFB3',
            '&:hover': { textDecoration: 'underline' },
          }}
        >
          {name}
          {over !== null && <span style={{ fontWeight: 400, color: '#FFFFFF80' }}> · over {over}</span>}
        </Typography>
        {speakerOpen && <Box sx={{ my: 0.5 }}>{control}</Box>}
        <Typography component="div" sx={{ fontSize: 14, lineHeight: '22px', color: '#fff' }}>
          {turn.words.map((w, i) => {
            const ok = canSeek(w.start)
            return (
              <span
                key={i}
                data-testid={i === current ? 'transcript-current-word' : undefined}
                onClick={ok ? () => seek(w.start) : undefined}
                title={w.unsure ? 'The transcription was unsure about this word' : undefined}
                data-unsure={w.unsure || undefined}
                style={{
                  cursor: ok ? 'pointer' : 'default',
                  opacity: ok ? 1 : 0.35,
                  borderRadius: 3,
                  padding: '0 1px',
                  background: i === current ? '#3399FF66' : 'transparent',
                  ...(w.unsure && { color: '#FFFFFFA6', textDecoration: 'underline dotted #FFFFFF73', textUnderlineOffset: 3 }),
                }}
              >
                {w.text}{' '}
              </span>
            )
          })}
        </Typography>
      </Box>
    </Box>
  )
})

// Transcript tab: turns as paragraphs of word spans, windowed so only turns near the viewport
// render. The current word of everyone who is talking is highlighted, a turn that runs over another
// is indented, clicking a word seeks, and the list follows playback until the user scrolls by hand.
const ClipContextTranscript = ({ ctx, editing }) => {
  const { seek, canSeek } = useClipPlayer()
  const t = usePlayheadSource()
  const turns = React.useMemo(() => groupTurns(ctx.transcript), [ctx.transcript])
  const overIdx = React.useMemo(() => overlapIndexes(turns), [turns])
  const anyUnsure = React.useMemo(() => turns.some((turn) => turn.words.some((w) => w.unsure)), [turns])
  const speakerByLabel = React.useMemo(() => new Map(editing.speakers.map((s) => [s.label, s])), [editing.speakers])

  const boxRef = React.useRef(null)
  const measured = React.useRef(new Map())
  const [, bump] = React.useState(0)
  const [scrollTop, setScrollTop] = React.useState(0)
  const [follow, setFollow] = React.useState(true)
  const [openLabel, setOpenLabel] = React.useState(null)

  const width = boxRef.current ? boxRef.current.clientWidth : 0
  const heights = turns.map((turn, i) => measured.current.get(i) ?? estimateHeight(turn, width, overIdx[i] >= 0))
  const offsets = buildOffsets(heights)
  const { from, to } = visibleRange(offsets, scrollTop, VIEWPORT_PX, 3)

  // Measure rendered turns; real heights replace the estimates.
  React.useLayoutEffect(() => {
    const box = boxRef.current
    if (!box) return
    let changed = false
    box.querySelectorAll('[data-index]').forEach((el) => {
      const i = Number(el.dataset.index)
      const h = el.offsetHeight
      if (h && Math.abs((measured.current.get(i) ?? 0) - h) > 1) {
        measured.current.set(i, h)
        changed = true
      }
    })
    if (changed) bump((n) => n + 1)
  })

  const current = React.useMemo(() => currentWordsByTurn(turns, t), [turns, t])
  const followed = React.useMemo(() => followedTurn(turns, t), [turns, t])
  const followedWord = current.get(followed) ?? -1

  // Bring the followed turn into view: whole if it fits, otherwise the word being spoken in it.
  const showFollowed = (toTop) => {
    const box = boxRef.current
    if (!box || followed < 0) return
    const top = offsets[followed]
    const fits = heights[followed] <= box.clientHeight
    const out = top < box.scrollTop || top + heights[followed] > box.scrollTop + box.clientHeight
    const elsewhere = top >= box.scrollTop + box.clientHeight || top + heights[followed] <= box.scrollTop
    if (toTop || (fits ? out : elsewhere)) box.scrollTop = Math.max(0, top - 8)
    if (fits) return
    const word = box.querySelector(`[data-index="${followed}"] [data-testid="transcript-current-word"]`)
    if (!word) return
    const frame = box.getBoundingClientRect()
    const at = word.getBoundingClientRect()
    if (at.top < frame.top || at.bottom > frame.bottom) box.scrollTop += at.top - frame.top - box.clientHeight / 3
  }

  // Auto-follow. Besides the turn and its word, two things are watched: whether the turn is rendered
  // (after a jump its word can be found only then), and its offset and height (real heights replacing
  // estimates move it; not while a Speaker's control is open, or opening one would scroll it away).
  const rendered = followed >= from && followed < to
  const place = openLabel === null && followed >= 0 ? `${offsets[followed]} ${heights[followed]}` : null
  React.useEffect(() => {
    if (follow) showFollowed(false)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [followed, followedWord, rendered, place, follow])

  const stopFollowing = () => setFollow(false)
  const resume = () => {
    setFollow(true)
    showFollowed(true)
  }
  const toggleSpeaker = React.useCallback((label) => setOpenLabel((l) => (l === label ? null : label)), [])

  if (!turns.length) return <Typography sx={{ color: '#FFFFFF80', fontSize: 13 }}>No speech in this Clip.</Typography>

  const nameOf = (label) => speakerName(speakerByLabel.get(label), label)
  const control = (label) => {
    const s = speakerByLabel.get(label) || { label, status: 'anonymous' }
    return (
      <SpeakerControl speaker={s} persons={editing.persons} canName={editing.canReview} busy={editing.busy} onSet={editing.onSet} />
    )
  }

  return (
    <Box data-testid="context-transcript" sx={{ position: 'relative' }}>
      <Box
        ref={boxRef}
        data-testid="transcript-scroll"
        onScroll={(e) => setScrollTop(e.currentTarget.scrollTop)}
        onWheel={stopFollowing}
        tabIndex={0}
        onKeyDown={(e) => e.target === e.currentTarget && SCROLL_KEYS.has(e.key) && stopFollowing()}
        onTouchMove={stopFollowing}
        onPointerDown={(e) => e.target === e.currentTarget && stopFollowing()}
        sx={{ height: VIEWPORT_PX, overflowY: 'auto', pr: 1 }}
      >
        <Box style={{ height: offsets[from] }} />
        {turns.slice(from, to).map((turn, k) => {
          const i = from + k
          return (
            <Turn
              key={i}
              index={i}
              turn={turn}
              speaker={speakerByLabel.get(turn.speaker)}
              name={nameOf(turn.speaker)}
              over={overIdx[i] >= 0 ? nameOf(turns[overIdx[i]].speaker) : null}
              current={current.get(i) ?? -1}
              canSeek={canSeek}
              seek={seek}
              speakerOpen={openLabel === turn.speaker}
              onToggleSpeaker={toggleSpeaker}
              control={openLabel === turn.speaker ? control(turn.speaker) : null}
            />
          )
        })}
        <Box style={{ height: offsets[turns.length] - offsets[to] }} />
      </Box>
      {anyUnsure && (
        <Typography sx={{ color: '#FFFFFF73', fontSize: 11, mt: 0.5 }} data-testid="transcript-unsure-note">
          Dotted words: the transcription was unsure and may have misheard them.
        </Typography>
      )}
      {editing.error && (
        <Typography variant="caption" color="error">
          {editing.error}
        </Typography>
      )}
      {!follow && (
        <Button size="small" variant="contained" onClick={resume} data-testid="transcript-follow" sx={{ position: 'absolute', right: 16, bottom: 8 }}>
          Follow playback
        </Button>
      )}
    </Box>
  )
}

export default ClipContextTranscript
