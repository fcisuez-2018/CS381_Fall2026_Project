// tests for the lib helpers

import { describe, expect, it } from 'vitest'
import { toQuery } from '../api/client.js'
import { CLASS_COLORS, classFor, colorFor, legendRows, NO_VALUE_COLOR } from './colorScale.js'
import { digitsForBreaks, number, withUnit } from './format.js'
import { histogram } from './statistics.js'

const BREAKS = [10, 20, 30, 40, 50, 60, 70]

describe('classFor', () => {
  it('sorts values inside and outside the range', () => {
    expect([-5, 9.9, 15, 25, 35, 45, 55, 65, 71, 9999].map((v) => classFor(v, BREAKS))).toEqual([
      1, 1, 2, 3, 4, 5, 6, 7, 8, 8,
    ])
  })
  it('puts edge values where the legend says', () => {
    expect(BREAKS.map((v) => classFor(v, BREAKS))).toEqual([2, 3, 4, 5, 6, 7, 7])
  })
  it('has no class for missing values', () => {
    expect([null, undefined, NaN].map((v) => classFor(v, BREAKS))).toEqual([null, null, null])
    expect(colorFor(null, BREAKS)).toBe(NO_VALUE_COLOR)
  })
  it('uses one class when all values are equal', () => {
    expect(classFor(12, [])).toBe(1)
    expect(legendRows([], String)).toHaveLength(1)
  })
  it('writes the legend from high to low', () => {
    const rows = legendRows(BREAKS, String)
    expect(rows.map((r) => r.label)).toEqual([
      '> 70', '60 – 70', '50 – 60', '40 – 50', '30 – 40', '20 – 30', '10 – 20', '< 10',
    ])
    expect(rows[0].color).toBe(CLASS_COLORS[7])
    expect(CLASS_COLORS).toEqual([
      '#2DD32B', '#ADFF5C', '#FFFF33', '#FFD633', '#FFAD33', '#FF8533', '#FF3333', '#D73333',
    ])
  })
})

describe('statistics', () => {
  it('counts every value once', () => {
    const bins = histogram([0, 1, 2, 3, 4, 10], 5)
    expect(bins.map((b) => b.count)).toEqual([2, 2, 1, 0, 1])
  })
})

describe('format', () => {
  it('shows missing values as a dash and never as zero', () => {
    expect(withUnit(null, 'kW')).toBe('–')
    expect(withUnit(0, 'kW')).toBe('0.0 kW')
    expect(number(-0.01, 1)).toBe('0.0')
  })
  it('adds decimals until legend values differ', () => {
    expect(digitsForBreaks([11.41, 11.44, 11.52], 1)).toBe(2)
    expect(digitsForBreaks([1, 2, 3], 0)).toBe(0)
  })
})

describe('toQuery', () => {
  it('writes lists, filters and leaves out what is empty', () => {
    expect(toQuery({ a: 1, list: ['x', 'y'], none: [], gone: null, text: '' })).toBe('?a=1&list=x%2Cy')
    const query = new URLSearchParams(toQuery({ filter: [{ column: 'slope_deg', min: 0 }] }))
    expect(JSON.parse(query.get('filter'))).toEqual([{ column: 'slope_deg', min: 0 }])
    expect(toQuery()).toBe('')
  })
})
