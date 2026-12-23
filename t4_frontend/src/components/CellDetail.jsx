import { Link } from 'react-router'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useCell, useChartSeries } from '../api/queries.js'
import { useViewState } from '../app/viewState.js'
import { coordinates, metricValue, METRICS, number, periodName, RULES, STATUS, withUnit } from '../lib/format.js'
import { Button } from './controls.jsx'
import { ErrorMessage, Message } from './Message.jsx'
import { REGION_NAMES } from './options.js'

function Rules({ row }) {
  return (
    <ul className="text-small">
      {Object.entries(RULES).map(([id, text]) => {
        const failed = row.failed_rules.includes(id)
        return (
          <li key={id} className="flex justify-between gap-3 border-b border-line py-1">
            <span>{text}</span>
            <span className={failed ? 'font-semibold text-danger' : 'text-ok'}>{failed ? 'Yes' : 'No'}</span>
          </li>
        )
      })}
    </ul>
  )
}

function PowerByMonth({ source, cell }) {
  const series = useChartSeries({ source, kind: 'time', variables: ['power_kw'], region: 'all', period: 'annual', cell })
  if (!series.data) return <div className="h-40" />
  return (
    <ResponsiveContainer width="100%" height={160}>
      <BarChart data={series.data.points} margin={{ top: 4, right: 0, bottom: 0, left: -20 }} accessibilityLayer>
        <CartesianGrid vertical={false} stroke="#D9D2C5" />
        <XAxis dataKey="label" tickFormatter={(name) => name[0]} interval={0} tick={{ fontSize: 13, fill: '#6A6156' }} tickLine={false} />
        <YAxis tickCount={4} tick={{ fontSize: 13, fill: '#6A6156' }} tickLine={false} axisLine={false} />
        <Tooltip formatter={(value) => [metricValue(value, 'power_kw'), 'Average power']} isAnimationActive={false} />
        <Bar dataKey="power_kw" fill="#6B4A32" isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
}

// details of one cell, used by map and data pages
export function CellDetail({ source, cellId, period, links = [], onClose }) {
  const { params } = useViewState()
  const query = useCell(source, cellId, period)
  const row = query.data?.rows[0]
  const shared = new URLSearchParams(params)
  shared.set('cell', cellId)

  return (
    <aside aria-label="Selected cell" className="min-w-0 rounded-sm border border-line bg-panel p-4">
      <div className="flex items-start justify-between gap-3">
        <h2>{row ? (cellId.startsWith('cell-') ? `Cell in ${REGION_NAMES[row.region]}` : cellId) : 'Selected cell'}</h2>
        <Button onClick={onClose}>Close</Button>
      </div>
      {query.isPending && <Message>Loading this cell…</Message>}
      {query.isError && <ErrorMessage error={query.error} />}
      {query.isSuccess && !row && <Message>This run has no such cell. Close this panel and pick another.</Message>}
      {row && (
        <>
          <p className="text-small text-ink-soft">
            {coordinates(row.latitude, row.longitude)}, {periodName(period)}
          </p>
          <dl className="mt-3 grid grid-cols-[1fr_auto]">
            {Object.keys(METRICS).map((id) => (
              <div key={id} className="contents">
                <dt className="border-b border-line py-1">{METRICS[id].label}</dt>
                <dd className="border-b border-line py-1 text-right font-semibold tabular-nums">{metricValue(row[id], id)}</dd>
              </div>
            ))}
          </dl>
          <h3 className="mt-4 mb-1">Average power by month (kW)</h3>
          <PowerByMonth source={source} cell={cellId} />
          <h3 className="mt-4">{STATUS[row.status]} for a plant</h3>
          <Rules row={row} />
          <p className="mt-2 text-small text-ink-soft">
            {row.grid_rule_conflict
              ? `The two distances to a power line disagree: ${withUnit(row.grid_distance_dataset_km, 'km')} in the dataset, ${withUnit(row.grid_distance_computed_km, 'km')} measured to the drawn lines.`
              : `${number(row.grid_distance_km ?? null)} km to the nearest power line (approximate).`}
          </p>
          <p className="mt-3 flex flex-wrap gap-x-4">
            {links.map(([path, name]) => (
              <Link key={path} to={{ pathname: path, search: shared.toString() }}>
                {name}
              </Link>
            ))}
          </p>
        </>
      )}
    </aside>
  )
}
