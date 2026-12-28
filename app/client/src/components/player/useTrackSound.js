import { useEffect, useState } from 'react'
import { useMedia } from '@videojs/react'
import { getUrl } from '../../common/utils'
import { createTrackSound } from './trackSound'

/**
 * The trackSound of the Clip in this player, or null for a Clip without Tracks. It lives as long
 * as the video element plays this Clip, so another Clip starts as its Mix again.
 *
 * `clipTracks` is {videoId, tracks, files}, the last two from the Clip's details (`tracks` and
 * `track_files`).
 */
const useTrackSound = ({ videoId, tracks, files } = {}) => {
  const media = useMedia()
  const [sound, setSound] = useState(null)
  const hasTracks = tracks?.length > 0
  const possible = Boolean(files)

  useEffect(() => {
    if (!media || !hasTracks) return undefined
    const made = createTrackSound(media, {
      urlOf: (track) => `${getUrl()}/api/video/${videoId}/tracks/${track}`,
      tracks,
      files: possible,
    })
    setSound(made)
    return () => {
      made.destroy()
      setSound(null)
    }
    // Which Tracks a Clip has never changes, and `possible` is passed on below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [media, videoId, hasTracks])

  useEffect(() => {
    sound?.setFiles(possible)
  }, [sound, possible])
  return sound
}

export default useTrackSound
