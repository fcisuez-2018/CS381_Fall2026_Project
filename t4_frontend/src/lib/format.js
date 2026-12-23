// names, units and rounding

export const METRICS = {
  power_kw: { label: 'Average power', unit: 'kW', digits: 1 },
  irradiance: { label: 'Solar radiation', unit: 'W/m²', digits: 0 },
  air_temp_c: { label: 'Air temperature', unit: '°C', digits: 1 },
  delta_t_k: { label: 'Temperature rise', unit: 'K', digits: 1 },
  slope_deg: { label: 'Ground slope', unit: '°', digits: 1 },
}

export const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

export const RULES = {
  slope_above_limit: 'Slope over 8°',
  protected_reserve: 'Inside a protected reserve',
  excluded_land_cover: 'Built-up area, water or wetland',
  grid_distance_above_limit: 'More than 15 km from a power line',
}

export const STATUS = { eligible: 'Suitable', excluded: 'Not suitable', unknown: 'Not enough data' }

export const ORIGINS = {
  REAL: 'Real measurements',
  REAL_WITH_ASSUMPTIONS: 'Real, with some assumed values',
  SYNTHETIC: 'Made-up data, not measured',
}

const MISSING = '–'

export function number(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(value)) return MISSING
  const text = value.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })
  return /^-0(\.0+)?$/.test(text) ? text.slice(1) : text
}

// number with unit, dash if missing
export function withUnit(value, unit, digits = 1) {
  const text = number(value, digits)
  if (text === MISSING || !unit) return text
  return unit === '°' ? `${text}°` : `${text} ${unit}`
}

export function metricValue(value, metric) {
  const { unit, digits } = METRICS[metric]
  return withUnit(value, unit, digits)
}

export function coordinates(latitude, longitude) {
  return `${latitude.toFixed(2)}° N, ${longitude.toFixed(2)}° E`
}

// month number to name
export function periodName(period) {
  return period === 'annual' ? 'whole year' : MONTHS[Number(period) - 1]
}

// enough decimals to tell the breaks apart
export function digitsForBreaks(breaks, base) {
  for (let digits = base; digits < 4; digits += 1) {
    if (new Set(breaks.map((value) => value.toFixed(digits))).size === breaks.length) return digits
  }
  return 4
}

export function time(iso) {
  return new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

export function dateTime(iso) {
  return new Date(iso).toLocaleString('en-GB', {
    day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}
