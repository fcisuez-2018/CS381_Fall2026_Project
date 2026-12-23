// desert around the plant, only for looks

// flat ground up to here
export const FLAT = 392
const DUNES = 330
// a bit lower than the yard so they dont flicker
const LOW = -0.5
export const ROAD_WIDTH = 7

// random numbers, same every time
export function randomFrom(seed) {
  let state = seed
  return () => {
    state = (state * 16807) % 2147483647
    return state / 2147483647
  }
}

const smooth = (from, to, value) => {
  const t = Math.min(1, Math.max(0, (value - from) / (to - from)))
  return t * t * (3 - 2 * t)
}

// dune shape, one long side and one steep side
function dune(t) {
  const phase = t - Math.floor(t)
  return phase < 0.72 ? smooth(0, 0.72, phase) : 1 - smooth(0.72, 1, phase)
}

// road goes out from the gate
export const roadX = (z) => Math.max(0, z - 300) ** 2 * 0.00035

// ground height in m
export function groundHeight(x, z) {
  const away = Math.hypot(x, z)
  const rise = smooth(FLAT, FLAT + DUNES, away)
  if (rise === 0) return LOW
  const wander = Math.sin(z * 0.0061 + 1) * 34 + Math.sin(z * 0.017 + x * 0.004) * 11
  const big = dune((x * 0.86 + z * 0.3 + wander) / 210) * (9 + 5 * Math.sin(x * 0.0037 + z * 0.0052))
  const small = dune((x * 0.7 - z * 0.45 + wander * 0.6) / 83) * 2.6
  const road = z > 0 ? smooth(14, 90, Math.abs(x - roadX(z))) : 1
  return LOW + rise * (big + small) * road
}

// center to fence
export const fenceAt = (collector) => collector + 26

// random spots, not on the road
export function scatter(count, from, to, seed) {
  const random = randomFrom(seed)
  const places = []
  while (places.length < count) {
    const a = random() * Math.PI * 2
    const r = from + (to - from) * Math.sqrt(random())
    const x = r * Math.sin(a)
    const z = r * Math.cos(a)
    if (z > 0 && Math.abs(x - roadX(z)) < 14) continue
    places.push({ x, z, size: random(), turn: random() * Math.PI * 2 })
  }
  return places
}

// ring of mountains
export function ridge(seed, height, steps = 220) {
  const random = randomFrom(seed)
  const waves = Array.from({ length: 9 }, (_, i) => ({ times: 2 + i * i, size: 1 / (1 + i), shift: random() * Math.PI * 2 }))
  return Array.from({ length: steps + 1 }, (_, i) => {
    const a = (i / steps) * Math.PI * 2
    const sum = waves.reduce((total, w) => total + Math.abs(Math.sin((a * w.times) / 2 + w.shift)) * w.size, 0)
    return [a, height * (0.18 + 0.42 * sum * (0.6 + 0.4 * Math.sin(a * 3 + seed)))]
  })
}
