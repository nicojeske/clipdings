// What a Speaker label says. The server gives the labels.

// Everything on the Mic, in a Transcript made from the Tracks. No editor hands it out.
export const MIC = 'mic'

// Whether a Clip Context's transcript was made from the Tracks. Only then `mic` is the Recorder.
export const fromTracks = (transcript) => Boolean(transcript) && transcript.made_from === 'tracks'

// What the Mic's Speaker is called while nobody knows who it is; null for any other label.
export const unnamedMic = (label) => (label === MIC ? 'Recorder' : null)

// Any other Speaker label is `speaker_<n>`; its number orders the Speakers and picks their colour.
export const labelNumber = (label) => {
  const m = /(\d+)$/.exec(label || '')
  return m ? Number(m[1]) : -1
}
