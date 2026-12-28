// What the video modal knows of a trim after it was changed.

// `video` with what `details` say about its trim; unchanged when they are another video's.
export const withTrimDetails = (video, { video_id, track_files, info }) =>
  video && video.video_id === video_id ? { ...video, track_files, info: { ...video.info, ...info } } : video

// The details of a video whose trim the server has just removed. That is done, so a request that fails here
// doesn't undo it: then only the Tracks stay unavailable, until the video is opened again.
// getDetails(videoId) -> Promise of the axios response.
export const detailsWithoutTrim = (videoId, getDetails) =>
  getDetails(videoId).then(
    (res) => res.data,
    () => ({ video_id: videoId, track_files: false, info: { start_time: null, end_time: null, has_crop: false } }),
  )
