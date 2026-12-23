// lists for the dropdowns

import { dateTime, METRICS, MONTHS } from '../lib/format.js'

export const REGION_OPTIONS = [
  ['suez', 'Suez'],
  ['ismailia', 'Ismailia'],
  ['port_said', 'Port Said'],
  ['sinai', 'Whole of Sinai'],
]
// also includes sites outside the four regions
export const ALL_REGION_OPTIONS = [...REGION_OPTIONS, ['all', 'All regions']]
export const REGION_NAMES = { ...Object.fromEntries(REGION_OPTIONS), sinai: 'Sinai', all: 'all regions' }
export const PERIOD_OPTIONS = [['annual', 'Whole year'], ...MONTHS.map((name, i) => [String(i + 1), name])]
export const METRIC_OPTIONS = Object.entries(METRICS).map(([id, metric]) => [id, metric.label])

// finished runs, newest first
export const runOptions = (runs) =>
  (runs ?? []).filter((run) => run.status === 'completed').map((run) => [run.run_id, `${run.source_description} (run of ${dateTime(run.started_at)})`])
