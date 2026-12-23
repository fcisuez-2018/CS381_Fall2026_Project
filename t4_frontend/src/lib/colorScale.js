// heatmap colors, lowest first
export const CLASS_COLORS = [
  '#2DD32B', '#ADFF5C', '#FFFF33', '#FFD633', '#FFAD33', '#FF8533', '#FF3333', '#D73333',
]

export const NO_VALUE_COLOR = '#C9C5BD'

// chart colors
export const SERIES_COLORS = ['#6B4A32', '#C17A2B', '#4B6F73', '#8C9A55', '#A4553F']

// class from 1 to 8, null if no value. breaks are the 7 inner edges
export function classFor(value, breaks) {
  if (value === null || value === undefined || Number.isNaN(value)) return null
  const last = breaks.length - 1
  let result = 1
  breaks.forEach((edge, index) => {
    if (index === last && index > 0 ? value > edge : value >= edge) result = index + 2
  })
  return result
}

export function colorFor(value, breaks) {
  const found = classFor(value, breaks)
  return found === null ? NO_VALUE_COLOR : CLASS_COLORS[found - 1]
}

// darker color for borders
export function darker(hex) {
  const part = (start) => Math.round(parseInt(hex.slice(start, start + 2), 16) * 0.72).toString(16).padStart(2, '0')
  return `#${part(1)}${part(3)}${part(5)}`
}

// legend rows, highest first
export function legendRows(breaks, format) {
  if (breaks.length === 0) return [{ color: CLASS_COLORS[0], label: 'One value everywhere' }]
  const last = breaks.length - 1
  return CLASS_COLORS.slice(0, breaks.length + 1)
    .map((color, index) => {
      if (index === 0) return { color, label: `< ${format(breaks[0])}` }
      if (index > last) return { color, label: `> ${format(breaks[last])}` }
      return { color, label: `${format(breaks[index - 1])} – ${format(breaks[index])}` }
    })
    .reverse()
}
