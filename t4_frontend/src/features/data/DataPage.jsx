// data page with filters

import { useMutation } from '@tanstack/react-query'
import { useCallback, useDeferredValue, useState } from 'react'
import { fetchCsv, useDataRows, useRuns } from '../../api/queries.js'
import { useViewState } from '../../app/viewState.js'
import { CellDetail } from '../../components/CellDetail.jsx'
import { Button, Checkbox, ControlRow, Select, TextField } from '../../components/controls.jsx'
import { ErrorMessage, Message, NoRuns } from '../../components/Message.jsx'
import { ALL_REGION_OPTIONS, PERIOD_OPTIONS, runOptions } from '../../components/options.js'
import { save } from '../../lib/download.js'
import { ORIGINS } from '../../lib/format.js'
import { DataGrid } from './DataGrid.jsx'

function ColumnPicker({ columns, visibility, onChange }) {
  return (
    <details className="relative">
      <summary className="flex h-9 items-center rounded-sm border border-line bg-panel px-3 hover:border-ink-soft">Columns</summary>
      <div className="absolute right-0 z-40 mt-1 max-h-[60vh] w-72 overflow-y-auto rounded-sm border border-line bg-panel p-3 shadow-menu max-sm:right-auto max-sm:left-0">
        {columns.map((column) => (
          <div key={column.id}>
            <Checkbox
              label={column.label} disabled={!column.available || column.id === 'cell_id'}
              checked={visibility[column.id]} onChange={(on) => onChange(column.id, on)}
            />
            {!column.available && <p className="-mt-1 mb-1 ml-6 text-small text-ink-soft">Not in this dataset</p>}
          </div>
        ))}
      </div>
    </details>
  )
}

export function DataPage() {
  const { view, setView } = useViewState()
  const { run, region, period, cell } = view
  const runs = useRuns()
  const [search, setSearch] = useState('')
  const [filters, setFilters] = useState({})
  const [showFilters, setShowFilters] = useState(false)
  const [sorting, setSorting] = useState([])
  const [choices, setChoices] = useState({})

  const text = useDeferredValue(search.trim())
  const filter = Object.entries(filters).map(([column, value]) => ({ column, ...value }))
  if (text) filter.push({ search: text })
  const sort = sorting[0] && `${sorting[0].desc ? '-' : ''}${sorting[0].id}`
  const query = useDataRows(run, { region, period, sort, filter })

  const { fetchNextPage, isFetchingNextPage } = query
  const needMore = useCallback(() => !isFetchingNextPage && fetchNextPage(), [fetchNextPage, isFetchingNextPage])
  const setFilter = useCallback((column, value) => {
    setFilters((previous) => {
      const next = { ...previous }
      if (value) next[column] = value
      else delete next[column]
      return next
    })
  }, [])

  const first = query.data?.pages[0]
  const rows = query.data?.pages.flatMap((page) => page.rows) ?? []
  const columns = first?.columns ?? []
  const visibility = Object.fromEntries(columns.map((c) => [c.id, c.available && (choices[c.id] ?? true)]))
  const download = useMutation({
    mutationFn: async () => {
      const shown = columns.filter((c) => visibility[c.id]).map((c) => c.id)
      save(`scpp-${region}-${period}.csv`, await fetchCsv(run, { region, period, sort, filter, columns: shown }))
    },
  })
  const filtered = filter.length > 0

  return (
    <>
      <h1>Data</h1>
      <ControlRow label="Data controls">
        <Select label="Dataset or run" value={run} options={runOptions(runs.data?.runs)} onChange={(value) => setView({ run: value, cell: null })} />
        <Select label="Region" value={region} options={ALL_REGION_OPTIONS} onChange={(value) => setView({ region: value, cell: null })} />
        <Select label="Month" value={period} options={PERIOD_OPTIONS} onChange={(value) => setView({ period: value })} />
        <TextField label="Search" type="search" value={search} onChange={setSearch} className="w-44" />
        <Button aria-pressed={showFilters} onClick={() => setShowFilters((on) => !on)}>{showFilters ? 'Hide filters' : 'Filter columns'}</Button>
        <ColumnPicker columns={columns} visibility={visibility} onChange={(id, on) => setChoices((previous) => ({ ...previous, [id]: on }))} />
        <Button onClick={() => download.mutate()} disabled={!rows.length || download.isPending}>
          Download CSV
        </Button>
      </ControlRow>

      {(runs.isError || query.isError) && <ErrorMessage error={runs.error ?? query.error} title="The data couldn’t be loaded" />}
      {runs.isSuccess && !run && <NoRuns />}
      {download.isError && <ErrorMessage error={download.error} title="The file couldn’t be saved" />}
      {!runs.isError && query.isPending && !(runs.isSuccess && !run) && <Message>Loading the data…</Message>}
      {first && (
        <>
          <p className="text-small text-ink-soft" aria-live="polite">
            {first.total.toLocaleString('en-US')} {first.total === 1 ? 'row' : 'rows'}. {ORIGINS[first.data_origin]}.
            {columns.some((c) => c.assumed) && ' Values with a dotted underline are assumed.'}
          </p>
          <div className="flex grow flex-col gap-4 min-[900px]:flex-row">
            <div className="relative h-[70dvh] min-w-0 min-[900px]:h-auto min-[900px]:min-h-[480px] min-[900px]:grow">
              <div className="absolute inset-0">
                <DataGrid
                  columns={columns} rows={rows} total={first.total} visibility={visibility} sorting={sorting} onSorting={setSorting}
                  filters={filters} onFilter={setFilter} showFilters={showFilters} onNeedMore={needMore}
                  selected={cell} onSelect={(id) => setView({ cell: id })}
                />
              </div>
              {first.total === 0 && (
                <div className="absolute top-36 left-0">
                  <Message title="No rows match">
                    {filtered ? 'Clear the search or a filter to see more rows.' : 'This run has nothing in this region. Choose another region or run.'}
                  </Message>
                </div>
              )}
            </div>
            {cell && (
              <div className="min-[900px]:w-[340px] min-[900px]:shrink-0">
                <CellDetail source={run} cellId={cell} period={period} onClose={() => setView({ cell: null })} links={[['/', 'Show on the map'], ['/charts', 'Open in Charts']]} />
              </div>
            )}
          </div>
        </>
      )}
    </>
  )
}
