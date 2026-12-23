// chart settings

import { METRICS } from '../../lib/format.js'

export const TYPES = [
  ['line', 'Solid line'],
  ['dotted', 'Dotted line'],
  ['regression', 'Regression line'],
  ['histogram', 'Histogram'],
  ['pie', 'Pie'],
]

export const VARIABLES = {
  ...METRICS,
  power_kw: { ...METRICS.power_kw, label: 'Power' }, // live value, not an average
  elevation_m: { label: 'Elevation', unit: 'm', digits: 0 },
  grid_distance_km: { label: 'Grid distance', unit: 'km', digits: 1 },
  air_speed_ms: { label: 'Air speed', unit: 'm/s', digits: 2 },
  base_temp_c: { label: 'Chimney base temperature', unit: '°C', digits: 1 },
  pressure_pa: { label: 'Pressure drop', unit: 'Pa', digits: 0 },
  turbine_rpm: { label: 'Turbine speed', unit: 'rpm', digits: 0 },
  wind_ms: { label: 'Wind', unit: 'm/s', digits: 1 },
  humidity_pct: { label: 'Humidity', unit: '%', digits: 0 },
}
const RESULTS = [...Object.keys(METRICS), 'air_speed_ms', 'elevation_m', 'grid_distance_km']
const SENSORS = ['power_kw', 'irradiance', 'air_temp_c', 'base_temp_c', 'delta_t_k', 'air_speed_ms', 'turbine_rpm', 'pressure_pa', 'wind_ms', 'humidity_pct']

// what can be drawn from a run and from the sensors
export const SOURCES = {
  results: {
    types: TYPES, variables: RESULTS, overTime: ['power_kw', 'irradiance', 'air_temp_c', 'delta_t_k'],
    vars: ['power_kw'], x: 'elevation_m',
  },
  sensors: {
    types: TYPES.filter(([id]) => id !== 'pie'), variables: SENSORS, overTime: SENSORS, vars: ['power_kw', 'irradiance'], x: 'irradiance',
  },
}
export const MINUTES = [['1', 'Last minute'], ['5', 'Last 5 minutes'], ['15', 'Last 15 minutes'], ['60', 'Last hour']]

const INPUTS = ['irradiance', 'air_temp_c']
const OUTPUTS = ['power_kw', 'delta_t_k', 'air_speed_ms']

// true when y is calculated from x
export const isCalculated = (x, y) => INPUTS.includes(x) && OUTPUTS.includes(y)

export const GROUPS = [
  ['power_class', 'Power class'],
  ['status', 'Suitability'],
  ['reason', 'Reason excluded'],
]

export const nameWithUnit = (id) => `${VARIABLES[id].label} (${VARIABLES[id].unit === '°' ? 'degrees' : VARIABLES[id].unit})`

export function listNames(ids) {
  const names = ids.map((id, i) => (i ? VARIABLES[id].label.toLowerCase() : VARIABLES[id].label))
  return names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names.at(-1)}` : names[0]
}

// same unit, same chart
export function byUnit(ids) {
  const groups = new Map()
  for (const id of ids) {
    const { unit } = VARIABLES[id]
    groups.set(unit, [...(groups.get(unit) ?? []), id])
  }
  return [...groups.values()]
}
