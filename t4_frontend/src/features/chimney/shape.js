// plant size in m, 1 unit = 1 m

export const ROOF_EDGE = 6
export const ROOF_CENTER = 14

// roof height and wall thickness are bigger than real so you can see them
export function plantShape({ height, radius, collector }) {
  const flare = radius * 1.25
  const baseTop = ROOF_CENTER + radius * 1.7
  return {
    height, radius, collector, baseTop, mouth: radius + flare, flare,
    wall: Math.max(0.35, radius * 0.09), turbineY: baseTop + radius * 0.35, bladeRadius: radius * 0.95,
  }
}

// roof height at distance r
export function roofHeight(shape, r) {
  return ROOF_CENTER - ((r - shape.mouth) / (shape.collector - shape.mouth)) * (ROOF_CENTER - ROOF_EDGE)
}

// points of the wall, from the roof curve up
export function wallProfile(shape, offset = 0) {
  const points = []
  for (let i = 0; i <= 16; i += 1) {
    const t = (i / 16) * (Math.PI / 2)
    points.push([
      shape.radius + offset + shape.flare * (1 - Math.sin(t)),
      ROOF_CENTER + offset * Math.cos(t) + (shape.baseTop - ROOF_CENTER) * (1 - Math.cos(t)),
    ])
  }
  for (let i = 1; i <= 12; i += 1) points.push([shape.radius + offset, shape.baseTop + ((shape.height - shape.baseTop) * i) / 12])
  return points
}

const PALE = [246, 226, 190]
const DEEP = [201, 82, 16]

// air color, fixed scale 0 to 45 K
export function airColor(rise) {
  const t = Math.min(1, Math.max(0, (rise ?? 0) / 45))
  return `rgb(${PALE.map((from, i) => Math.round(from + (DEEP[i] - from) * t)).join(', ')})`
}

// drawn turbine speed, not from the model
export const illustrativeRpm = (airSpeed, bladeRadius) => (60 * 6 * airSpeed) / (2 * Math.PI * bladeRadius)
