// airflow tests

import { describe, expect, it } from 'vitest'
import { evenStart, pathLengths, pointAt, roofSpeed, speedAt, warmth } from './airflow.js'
import { illustrativeRpm, plantShape, wallProfile } from './shape.js'

const PLANTS = [[194.6, 5.08, 122], [50, 10, 50], [500, 2, 250], [100, 10, 250]].map(([height, radius, collector]) => plantShape({ height, radius, collector }))
const AIR = { speed: 8.24, massFlow: 735, density: 1.1 }

describe('air path', () => {
  it('has no jumps and stays inside the walls', () => {
    for (const shape of PLANTS) {
      const lengths = pathLengths(shape)
      const wall = wallProfile(shape)
      for (const level of [0, 0.5, 1]) {
        let last = null
        for (let d = 0; d < lengths.total; d += 0.25) {
          const { r, y } = pointAt(shape, lengths, d, level, {})
          if (last) expect(Math.hypot(r - last.r, y - last.y)).toBeLessThan(1)
          last = { r, y }
          if (y > shape.baseTop && y < shape.height) expect(r).toBeLessThan(shape.radius)
          const nearest = Math.min(...wall.map(([wr, wy]) => (Math.abs(wy - y) < 0.3 ? wr : Infinity)))
          if (nearest < Infinity && y < shape.height) expect(r).toBeLessThan(nearest + 0.5)
        }
      }
    }
  })
  it('speeds up toward the chimney and reaches the speed of the model', () => {
    const [shape] = PLANTS
    const lengths = pathLengths(shape)
    expect(roofSpeed(shape, 60, 735, 1.1)).toBeGreaterThan(roofSpeed(shape, 120, 735, 1.1))
    expect(speedAt(shape, lengths, lengths.inward + lengths.bend + 10, AIR)).toBeCloseTo(8.24, 6)
    expect(speedAt(shape, lengths, 5, { ...AIR, speed: 0 })).toBe(0)
  })
  it('warms from the edge to the chimney', () => {
    const [shape] = PLANTS
    expect(warmth(shape, shape.collector)).toBe(0)
    expect(warmth(shape, shape.mouth)).toBe(1)
  })
  it('starts with points in every part of the way', () => {
    const [shape] = PLANTS
    const lengths = pathLengths(shape)
    const start = evenStart(shape, lengths, AIR, 500)
    expect(start.every((d) => d >= 0 && d <= lengths.total)).toBe(true)
    expect(start.filter((d) => d > lengths.inward + lengths.bend).length).toBeGreaterThan(80)
  })
  it('gives the documented turbine speed', () => {
    expect(illustrativeRpm(8.24, 5.08 * 0.95)).toBeCloseTo((60 * 6 * 8.24) / (2 * Math.PI * 4.826), 6)
  })
})
