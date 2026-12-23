// one hook for each endpoint
import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { follow, get, getFile, post } from './client.js'

const useGet = (path, params, options) =>
  useQuery({ queryKey: [path, params], queryFn: ({ signal }) => get(path, params, signal), ...options })

export const useMapRegions = () => useGet('/api/map/regions', undefined, { staleTime: Infinity })
export const useMapCells = (params) =>
  useGet('/api/map/cells', params, { placeholderData: keepPreviousData, enabled: Boolean(params.run_id) })
export const useLayers = (enabled) => useGet('/api/layers', undefined, { enabled })
export const useMaterials = () => useGet('/api/materials', undefined, { staleTime: Infinity })
export const useDatasets = () => useGet('/api/datasets')
export const useModels = () => useGet('/api/models')
export const useSites = (runId, enabled) => useGet(`/api/runs/${runId}/sites`, undefined, { enabled })
export const useCommands = () => useGet('/api/commands', { limit: 20 }, { refetchInterval: 5_000 })
export const useAudit = () => useGet('/api/audit', { limit: 20 }, { refetchInterval: 5_000 })
export const useChartSeries = (params, options) =>
  useGet('/api/charts/series', params, { placeholderData: keepPreviousData, ...options })

// checks progress every second while running
export const useRuns = () =>
  useGet('/api/runs', undefined, {
    refetchInterval: (query) => (query.state.data?.runs.some((run) => run.status === 'running') ? 1_000 : false),
  })

const PAGE_SIZE = 200

// loads more rows on scroll
export const useDataRows = (source, params) =>
  useInfiniteQuery({
    queryKey: ['/api/data', source, params],
    queryFn: ({ pageParam, signal }) => get(`/api/data/${source}`, { ...params, page: pageParam, page_size: PAGE_SIZE }, signal),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * last.page_size < last.total ? last.page + 1 : undefined),
    placeholderData: keepPreviousData,
    enabled: Boolean(source),
  })

// all matching rows as csv
export const fetchCsv = (source, params) => getFile(`/api/data/${source}/export`, params)

// one site, one period
export const useCell = (source, cellId, period) =>
  useQuery({
    queryKey: ['/api/data', source, 'cell', cellId, period],
    queryFn: ({ signal }) =>
      get(`/api/data/${source}`, { period, page: 1, page_size: 1, filter: [{ column: 'cell_id', values: [cellId] }] }, signal),
    enabled: Boolean(cellId && source),
    placeholderData: keepPreviousData,
  })

// sunniest hour of a month
export const useMidday = () => useMutation({ mutationFn: (params) => get('/api/map/midday', params) })

// result for one plant design. the page uses radius, the model uses diameter
export const useSolve = (design) =>
  useQuery({
    queryKey: ['/api/models/solve', design],
    queryFn: ({ signal }) =>
      post('/api/models/solve', {
        model_id: 'manzanares_chimney_v1',
        chimney_material: design.material,
        roof_cover: design.cover,
        geometry: {
          collector_diameter_m: design.collector * 2, chimney_height_m: design.height, chimney_diameter_m: design.radius * 2,
        },
        weather: { G_irrad: design.irradiance, T_air_c: design.air },
      }, { signal }),
    placeholderData: keepPreviousData,
  })

export function useStartRun() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body) => post('/api/runs', body),
    onSettled: () => client.invalidateQueries({ queryKey: ['/api/runs'] }),
  })
}

export function useSendCommand() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ token, ...body }) => post('/api/commands', body, { headers: token ? { 'X-Command-Token': token } : {} }),
    onSettled: () => {
      client.invalidateQueries({ queryKey: ['/api/commands'] })
      client.invalidateQueries({ queryKey: ['/api/audit'] })
    },
  })
}

const LATEST = ['/api/telemetry/latest', { limit: 360 }]

// sensor readings, newest first
export function useLiveReadings() {
  const client = useQueryClient()
  const query = useGet(...LATEST, { staleTime: 0 })
  const [connected, setConnected] = useState(false)
  useEffect(() => {
    let missed = false
    return follow('/api/telemetry/stream', {
      event: 'reading',
      onConnected: (now) => {
        setConnected(now)
        // load what we missed while disconnected
        if (now && missed) client.invalidateQueries({ queryKey: LATEST })
        missed = !now
      },
      onEvent: (reading) => client.setQueryData(LATEST, (old) => {
        if (!old || old.readings.some((item) => item.telemetry_id === reading.telemetry_id)) return old
        return { readings: [reading, ...old.readings].slice(0, LATEST[1].limit) }
      }),
    })
  }, [client])
  return { ...query, connected }
}
