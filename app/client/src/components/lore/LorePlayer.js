// The player that jumps to a citation, and its small floating window.
import React from 'react'
import { Box, IconButton, Typography } from '@mui/material'
import CloseIcon from '@mui/icons-material/Close'
import { VideoService } from '../../services'
import { getPosterUrl, getVideoSources } from '../../common/utils'
import { trimFromInfo } from '../enrichment/clipSeek'
import usePlayableSources from '../player/usePlayableSources'
import { playFrom } from './loreModel'

// What plays: `cue` {clip, citation, still} or null. Every play() starts the citation anew;
// show() only goes there, for a player that is open from the start.
export const useClipCue = () => {
  const [cue, setCue] = React.useState(null)
  const play = React.useCallback((clip, citation) => setCue({ clip, citation }), [])
  const show = React.useCallback((clip, citation) => setCue({ clip, citation, still: true }), [])
  const stop = React.useCallback(() => setCue(null), [])
  return { cue, play, show, stop }
}

let volume = 0.4 // kept from one clip to the next

const useDetails = (videoId) => {
  const [details, setDetails] = React.useState(null) // {videoId, info, extension}, `info` null when it failed
  React.useEffect(() => {
    let live = true
    VideoService.getDetails(videoId)
      .then(({ data }) => live && setDetails({ videoId, info: data.info, extension: data.extension || '.mp4' }))
      .catch(() => live && setDetails({ videoId, info: null }))
    return () => {
      live = false
    }
  }, [videoId])
  return details?.videoId === videoId ? details : null
}

export const ClipVideo = ({ cue, sx }) => {
  const { video_id: videoId } = cue.clip
  const ref = React.useRef(null)
  const details = useDetails(videoId)
  const [broken, setBroken] = React.useState(null) // the source that didn't play
  const sources = React.useMemo(
    () => (details?.info ? getVideoSources(videoId, details.info, details.extension, { defaultQuality: '720p' }) : null),
    [videoId, details],
  )
  const playable = usePlayableSources(sources)
  const src = playable && (playable.find((s) => s.selected) || playable[0]).src

  React.useEffect(() => {
    const video = ref.current
    if (!video || !src) return undefined
    const go = () => {
      video.currentTime = playFrom(cue.citation, trimFromInfo(details.info)) || 0
      if (cue.still) video.pause()
      else video.play().catch(() => {}) // the browser may want a click first
    }
    video.volume = volume
    if (video.readyState >= 1) go()
    else video.addEventListener('loadedmetadata', go, { once: true })
    return () => video.removeEventListener('loadedmetadata', go)
  }, [cue, src]) // eslint-disable-line react-hooks/exhaustive-deps

  const frame = { display: 'block', width: '100%', aspectRatio: '16/9', bgcolor: '#000', borderRadius: '8px', ...sx }
  if (details && (!details.info || broken === src))
    return <Box sx={{ ...frame, display: 'grid', placeItems: 'center' }}><Typography sx={{ fontSize: 13 }}>This clip can&apos;t be played.</Typography></Box>
  if (!src) return <Box sx={frame} />
  return (
    <Box
      component="video" ref={ref} key={src} src={src} poster={getPosterUrl(videoId)} controls playsInline preload="metadata"
      onVolumeChange={(e) => (volume = e.target.volume)} onError={() => setBroken(src)} sx={frame}
    />
  )
}

export const FloatingPlayer = ({ cue, onClose }) => {
  if (!cue) return null
  return (
    <Box
      role="region" aria-label="Player"
      sx={{ position: 'fixed', right: 24, bottom: 24, width: { xs: 'calc(100vw - 48px)', sm: 420 }, zIndex: 1250, bgcolor: '#041223', border: '1px solid #FFFFFF1A', borderRadius: '12px', p: 1, boxShadow: '0 16px 48px #000000CC' }}
    >
      <Box sx={{ display: 'flex', alignItems: 'center', pl: 1 }}>
        <Typography noWrap sx={{ flex: 1, fontSize: 13 }}>„{cue.citation.quote}“</Typography>
        <IconButton size="small" onClick={onClose} aria-label="Close player"><CloseIcon sx={{ fontSize: 18 }} /></IconButton>
      </Box>
      <ClipVideo cue={cue} />
    </Box>
  )
}
