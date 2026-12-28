import { labelNumber, MIC } from './speakerLabel'

const COLOURS = ['#4FC3F7', '#FFB74D', '#81C784', '#F06292', '#BA68C8', '#FFD54F', '#4DB6AC', '#E57373', '#9575CD']
const MIC_COLOUR = '#448AFF'

// One colour per Speaker label, the same wherever the Speaker is drawn.
export const speakerColour = (label) => (label === MIC ? MIC_COLOUR : COLOURS[Math.max(0, labelNumber(label)) % COLOURS.length])
