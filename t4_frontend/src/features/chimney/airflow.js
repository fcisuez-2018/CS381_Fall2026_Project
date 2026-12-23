// where the air goes and how fast
import { ROOF_CENTER, roofHeight } from './shape.js'

// slowest drawn speed (m/s)
export const SLOWEST = 1.5
const STEPS = 240

// air speed under the roof, v = m / (rho 2 pi r h)
export function roofSpeed(shape, r, massFlow, density) {
  return massFlow / (density * 2 * Math.PI * r * roofHeight(shape, r))
}

// 0 at the roof edge, 1 at the chimney
export function warmth(shape, r) {
  const share = (shape.collector ** 2 - r ** 2) / (shape.collector ** 2 - shape.mouth ** 2)
  return Math.min(1, Math.max(0, share))
}

// length of each part of the path
export function pathLengths(shape) {
  const inward = shape.collector - shape.mouth
  const bend = Math.hypot(shape.mouth - shape.radius * 0.7, shape.baseTop - ROOF_CENTER / 2) * 1.1
  const up = shape.height - shape.baseTop
  const out = Math.max(16, Math.min(60, shape.height * 0.2))
  return { inward, bend, up, out, total: inward + bend + up + out }
}

// point on the path, level 0 to 1 picks the streamline
export function pointAt(shape, lengths, distance, level, to) {
  const inner = shape.radius * (0.26 + 0.64 * Math.sqrt(level))
  const low = 0.5 + level * (ROOF_CENTER - 2)
  if (distance < lengths.inward) {
    const r = shape.collector - distance
    to.r = r
    to.y = 0.5 + level * (roofHeight(shape, r) - 2)
    to.heat = warmth(shape, r)
    to.alpha = Math.min(1, distance / 6)
    return to
  }
  to.heat = 1
  to.alpha = 1
  let rest = distance - lengths.inward
  if (rest < lengths.bend) {
    const t = rest / lengths.bend
    to.r = (1 - t) ** 2 * shape.mouth + (1 - (1 - t) ** 2) * inner
    to.y = (1 - t * t) * low + t * t * shape.baseTop
    return to
  }
  rest -= lengths.bend
  if (rest < lengths.up) {
    to.r = inner
    to.y = shape.baseTop + rest
    return to
  }
  rest -= lengths.up
  const left = Math.max(0, 1 - rest / lengths.out)
  to.r = inner * (1 + (1 - left) * 0.7)
  to.y = shape.height + rest
  to.heat = 0.35 + 0.65 * left
  to.alpha = left
  return to
}

// drawn speed, zero only if the air is still
export function speedAt(shape, lengths, distance, air) {
  if (air.speed <= 0.01) return 0
  const slowest = SLOWEST * Math.min(1, air.speed)
  if (distance < lengths.inward) {
    return Math.max(slowest, roofSpeed(shape, shape.collector - distance, air.massFlow, air.density))
  }
  const past = distance - lengths.inward - lengths.bend - lengths.up
  if (past > 0) return Math.max(slowest, air.speed * (1 - 0.6 * (past / lengths.out)))
  const bend = Math.min(1, (distance - lengths.inward) / lengths.bend)
  const mouth = Math.max(slowest, roofSpeed(shape, shape.mouth, air.massFlow, air.density))
  return mouth + (air.speed - mouth) * bend
}

// spreads the air evenly at the start
export function evenStart(shape, lengths, air, count) {
  const moving = air.speed > 0.01 ? air : { speed: 8, massFlow: 700, density: 1.1 }
  const times = [0]
  const step = lengths.total / STEPS
  for (let i = 0; i < STEPS; i += 1) times.push(times[i] + step / speedAt(shape, lengths, (i + 0.5) * step, moving))
  const start = new Float32Array(count)
  let slot = 0
  for (let i = 0; i < count; i += 1) {
    const at = ((i + 0.5) / count) * times[STEPS]
    while (times[slot + 1] < at) slot += 1
    start[i] = (slot + (at - times[slot]) / (times[slot + 1] - times[slot])) * step
  }
  return start
}
