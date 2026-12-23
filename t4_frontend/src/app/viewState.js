import { useCallback, useMemo } from 'react'
import { useSearchParams } from 'react-router'
import { useRuns } from '../api/queries.js'
import { METRICS } from '../lib/format.js'

const DEFAULTS = { region: 'sinai', metric: 'power_kw', period: 'annual' }
const REGIONS = ['suez', 'ismailia', 'port_said', 'sinai', 'all']
const GRID = 'satellite_grid_2025'
export const SHARED = ['run', 'region', 'metric', 'period']

const VALID = {
  region: (value) => REGIONS.includes(value),
  metric: (value) => value in METRICS,
  period: (value) => value === 'annual' || (Number.isInteger(Number(value)) && value >= 1 && value <= 12),
}

// newest satellite grid run, or the newest of any kind
function defaultRun(runs = []) {
  const finished = runs.filter((run) => run.status === 'completed')
  return (finished.find((run) => run.config.dataset_id === GRID) ?? finished[0])?.run_id ?? null
}

// page state is kept in the url so it can be shared
export function useViewState() {
  const [params, setParams] = useSearchParams()
  const runs = useRuns()

  const view = useMemo(() => {
    const read = (name) => (VALID[name](params.get(name) ?? '') ? params.get(name) : DEFAULTS[name])
    return {
      region: read('region'), metric: read('metric'), period: read('period'), cell: params.get('cell'),
      run: params.get('run') ?? defaultRun(runs.data?.runs),
    }
  }, [params, runs.data])

  const setView = useCallback(
    (changes) =>
      setParams(
        (previous) => {
          const next = new URLSearchParams(previous)
          for (const [name, value] of Object.entries(changes)) {
            if (value === null || value === undefined || value === '' || value === DEFAULTS[name]) next.delete(name)
            else next.set(name, value)
          }
          return next
        },
        { replace: true, preventScrollReset: true },
      ),
    [setParams],
  )

  const run = runs.data?.runs.find((item) => item.run_id === view.run) ?? null
  return { view, setView, params, run, runs, isGrid: run?.config.dataset_id === GRID }
}
