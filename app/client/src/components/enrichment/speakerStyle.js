// The label of everything on the Mic, in a Transcript made from the Tracks. The server gives it; no editor
// hands it out.
export const MIC = 'mic'

// Any other Speaker label is `speaker_<n>`; its number orders the Speakers and picks their colour.
export const labelNumber = (label) => {
  const m = /(\d+)$/.exec(label || '')
  return m ? Number(m[1]) : -1
}

const COLOURS = ['#4FC3F7', '#FFB74D', '#81C784', '#F06292', '#BA68C8', '#FFD54F', '#4DB6AC', '#E57373', '#9575CD']
const MIC_COLOUR = '#448AFF'

// One colour per Speaker label, the same wherever the Speaker is drawn.
export const speakerColour = (label) => (label === MIC ? MIC_COLOUR : COLOURS[Math.max(0, labelNumber(label)) % COLOURS.length])
