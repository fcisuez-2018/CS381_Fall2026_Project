// map page

import { useState } from 'react'
import { useLayers, useMapCells, useMapRegions, useRuns, useSites } from '../../api/queries.js'
import { useViewState } from '../../app/viewState.js'
import { CellDetail } from '../../components/CellDetail.jsx'
import { Checkbox, ControlRow, Select } from '../../components/controls.jsx'
import { ErrorMessage, Message, NoRuns } from '../../components/Message.jsx'
import { METRIC_OPTIONS, PERIOD_OPTIONS, REGION_NAMES, REGION_OPTIONS } from '../../components/options.js'
import { METRICS, periodName } from '../../lib/format.js'
import { HeatMap } from './HeatMap.jsx'
import { Legend } from './Legend.jsx'

const SCALES = [
  ['all', 'Same for all regions'],
  ['region', 'Fit to this region'],
]

export function MapPage() {
  const { view, setView, params } = useViewState()
  const { metric, period, run, cell } = view
  const region = view.region === 'all' ? 'sinai' : view.region
  const scale = params.get('scale') === 'region' ? 'region' : 'all'
  const onlySuitable = params.get('suitable') === '1'
  const [shown, setShown] = useState({ reserves: false, lines: false, sites: false })

  const regions = useMapRegions()
  const runs = useRuns()
  const cells = useMapCells({ run_id: run, region, metric, period: metric === 'slope_deg' ? 'annual' : period })
  const layers = useLayers(shown.reserves || shown.lines)
  const nasaRun = runs.data?.runs.find((item) => item.status === 'completed' && item.config.dataset_id === 'nasa_power_2025')
  const sites = useSites(nasaRun?.run_id, shown.sites && Boolean(nasaRun))

  const place = regions.data?.regions.find((item) => item.id === region)
  const when = metric === 'slope_deg' ? '' : `, ${periodName(period)}`
  const title = `${METRICS[metric].label} in ${REGION_NAMES[region]}${when}`
  const noRuns = runs.isSuccess && !run
  const failed = [runs, regions, cells].find((query) => query.isError)
  const toggle = (name) => (on) => setShown((previous) => ({ ...previous, [name]: on }))

  return (
    <>
      <h1>{title}</h1>
      <ControlRow label="Map controls">
        <Select label="Region" value={region} options={REGION_OPTIONS} onChange={(value) => setView({ region: value, cell: null })} />
        <Select label="Show" value={metric} options={METRIC_OPTIONS} onChange={(value) => setView({ metric: value })} />
        {metric !== 'slope_deg' && (
          <Select label="Period" value={period} options={PERIOD_OPTIONS} onChange={(value) => setView({ period: value })} />
        )}
        <Select label="Color scale" value={scale} options={SCALES} onChange={(value) => setView({ scale: value === 'all' ? null : value })} />
        <Checkbox label="Suitable sites only" checked={onlySuitable} onChange={(on) => setView({ suitable: on ? '1' : null })} />
      </ControlRow>
      {scale === 'region' && (
        <p className="text-small">Colors are stretched to this region and can’t be compared with others.</p>
      )}

      <div className="flex grow flex-col gap-4 min-[900px]:flex-row">
        <div className="relative isolate flex min-w-0 flex-col gap-2 min-[900px]:grow">
          <div className="relative isolate h-[70dvh] rounded-sm border border-line bg-panel min-[900px]:h-auto min-[900px]:min-h-[520px] min-[900px]:grow">
            {failed && <ErrorMessage error={failed.error} title="The map couldn’t be loaded" />}
            {noRuns && <NoRuns />}
            {!failed && !noRuns && !(place && cells.data) && <Message>Loading the map…</Message>}
            {place && cells.data && (
              <>
                <HeatMap
                  region={place} data={cells.data} breaks={cells.data.breaks[scale]} onlySuitable={onlySuitable}
                  selected={cell} onSelect={(id) => setView({ cell: id })}
                  shown={shown} layers={layers.data} sites={sites.data?.sites} attribution={regions.data.attribution}
                  label={`${title}. Use the arrow keys to move and Enter to open the cell in the middle.`}
                />
                <details className="absolute top-2 right-2 z-[500] rounded-sm border border-line bg-panel text-small sm:top-3 sm:right-3">
                  <summary className="px-3 py-2">Map layers</summary>
                  <div className="px-3 pb-2">
                    <Checkbox label="Protected reserves (approximate)" checked={shown.reserves} onChange={toggle('reserves')} />
                    <Checkbox label="High-voltage lines (approximate)" checked={shown.lines} onChange={toggle('lines')} />
                    <Checkbox label="NASA weather sites" checked={shown.sites} disabled={!nasaRun} onChange={toggle('sites')} />
                  </div>
                </details>
                {cells.data.cells.length === 0 && (
                  <div className="absolute top-3 left-14 z-[500] max-w-sm rounded-sm border border-line bg-panel">
                    <Message title="This run has no map cells">
                      It covers separate sites. Choose a satellite grid run on the Operations page to see the heatmap.
                    </Message>
                  </div>
                )}
              </>
            )}
          </div>
          {!failed && place && cells.data && <Legend metric={metric} breaks={cells.data.breaks[scale]} />}
        </div>
        {cell && (
          <div className="min-[900px]:w-[340px] min-[900px]:shrink-0">
            <CellDetail
              source={run} cellId={cell} period={period} onClose={() => setView({ cell: null })}
              links={[['/data', 'Open in Data'], ['/charts', 'Open in Charts'], ['/chimney', 'Use its weather in Chimney']]}
            />
          </div>
        )}
      </div>
      {cells.data && (
        <p className="text-small text-ink-soft">
          {cells.data.limitations.join(' ')} {cells.data.attribution}
        </p>
      )}
    </>
  )
}
