// charts page

import { useRef, useState } from 'react'
import { useChartSeries, useRuns } from '../../api/queries.js'
import { useViewState } from '../../app/viewState.js'
import { Button, Checkbox, ControlRow, Panel, Select, Slider, Table } from '../../components/controls.jsx'
import { ErrorMessage, Message, NoRuns } from '../../components/Message.jsx'
import { ALL_REGION_OPTIONS, PERIOD_OPTIONS, REGION_NAMES, runOptions } from '../../components/options.js'
import { CLASS_COLORS, legendRows, NO_VALUE_COLOR, SERIES_COLORS } from '../../lib/colorScale.js'
import { downloadCsv, downloadPng } from '../../lib/download.js'
import { digitsForBreaks, number, ORIGINS, periodName, RULES, STATUS, time } from '../../lib/format.js'
import { histogram } from '../../lib/statistics.js'
import { byUnit, GROUPS, isCalculated, listNames, MINUTES, SOURCES, VARIABLES } from './chartOptions.js'
import { HistogramPlot, PiePlot, RegressionPlot, TimePlot } from './plots.jsx'

const KINDS = { line: 'time', dotted: 'time', regression: 'pairs', histogram: 'values', pie: 'groups' }
const LIVE_INTERVAL = 2_000
const STATUS_ORDER = ['eligible', 'excluded', 'unknown']

const SOURCE_OPTIONS = [['sensors', 'Chimney sensors, live (simulated)'], ['results', 'Results on the map']]
const AXIS_WORDS = { month: 'by month', hour: 'by hour', day: 'by day' }
const FIRST_COLUMN = { month: 'Month', hour: 'Hour (UTC)', day: 'Day', time: 'Time' }

// chart choices are kept in the url
function useChartChoices(params) {
  const one = (name, fallback, allowed) => (allowed.includes(params.get(name)) ? params.get(name) : fallback)
  // sensors first, unless we came from a map cell
  const source = one('source', params.get('cell') ? 'results' : 'sensors', Object.keys(SOURCES))
  const { types, variables, overTime, vars, x } = SOURCES[source]
  const chosen = (params.get('vars') ?? '').split(',').filter((id) => overTime.includes(id))
  return {
    source, type: one('type', 'line', types.map(([id]) => id)), vars: chosen.length ? chosen : vars,
    x: one('x', x, variables), y: one('y', 'power_kw', variables), variable: one('variable', 'power_kw', variables),
    group: one('group', 'power_class', GROUPS.map(([id]) => id)),
    bins: Math.min(40, Math.max(5, Number(params.get('bins')) || 20)),
    minutes: one('minutes', '5', MINUTES.map(([value]) => value)),
  }
}

function makeSlices(data, group) {
  const total = data.groups.reduce((sum, g) => sum + g.count, 0)
  const digits = digitsForBreaks(data.breaks, 1)
  const names = legendRows(data.breaks, (v) => number(v, digits)).reverse()
  const order = group === 'power_class' ? [8, 7, 6, 5, 4, 3, 2, 1, 'none'] : group === 'status' ? STATUS_ORDER : null
  const groups = [...data.groups].sort((a, b) => (order ? order.indexOf(a.key) - order.indexOf(b.key) : b.count - a.count))
  return groups.map(({ key, count }, index) => {
    let name = STATUS[key]
    let color = SERIES_COLORS[index % SERIES_COLORS.length]
    if (group === 'reason') name = key === 'several' ? 'More than one reason' : RULES[key]
    if (group === 'status') color = SERIES_COLORS[[3, 4, 2][STATUS_ORDER.indexOf(key)]]
    if (group === 'power_class') {
      name = key === 'none' ? 'No value' : `${names[key - 1].label} kW`
      color = key === 'none' ? NO_VALUE_COLOR : CLASS_COLORS[key - 1]
    }
    return { key, name, count, color, share: count / total }
  })
}

// title, plot and table
function describe(choices, data, place, when, counted) {
  const { type, vars, x, y, variable, group, bins } = choices
  if (type === 'line' || type === 'dotted') {
    const { axis } = data
    return {
      title: axis === 'time' ? `${listNames(vars)} from the ${place}, ${when}` : `${listNames(vars)} ${AXIS_WORDS[axis]}, ${place}${axis === 'month' ? '' : `, ${when}`}`, empty: data.points.every((p) => vars.every((id) => p[id] === null)),
      plot: <TimePlot points={data.points} variables={vars} dotted={type === 'dotted'} axis={axis} />,
      columns: [{ id: 'label', label: FIRST_COLUMN[axis] }, ...vars.map((id) => ({ id, ...VARIABLES[id], number: true }))], rows: data.points,
    }
  }
  if (type === 'regression') {
    return {
      title: `${VARIABLES[y].label} against ${VARIABLES[x].label.toLowerCase()}, ${place}, ${when}`, empty: data.points.length === 0,
      plot: <RegressionPlot points={data.points} fit={data.fit} x={x} y={y} />,
      columns: [{ id: 'id', label: data.minutes ? 'Time' : 'Site or cell' }, { ...VARIABLES[x], id: 'x', number: true }, { ...VARIABLES[y], id: 'y', number: true }], rows: data.points,
    }
  }
  if (type === 'histogram') {
    const rows = histogram(data.values, bins)
    const { unit, digits } = VARIABLES[variable]
    return {
      title: `Spread of ${VARIABLES[variable].label.toLowerCase()}, ${place}, ${when}`, empty: rows.length === 0,
      plot: <HistogramPlot bins={rows} variable={variable} counted={counted} />,
      columns: [
        { id: 'from', label: 'From', unit, digits: digits + 1, number: true }, { id: 'to', label: 'To', unit, digits: digits + 1, number: true },
        { id: 'count', label: `Number of ${counted}`, digits: 0, number: true },
      ],
      rows,
    }
  }
  const rows = makeSlices(data, group).map((slice) => ({ ...slice, percent: slice.share * 100 }))
  const subject = { power_class: 'Area by average power', status: 'Area by suitability', reason: 'Unsuitable area by reason' }[group]
  return {
    title: `${subject}, ${place}${group === 'power_class' ? `, ${when}` : ''}`, empty: rows.length === 0, plot: <PiePlot slices={rows} counted={counted} />,
    key: rows.map(({ color, name, percent, count }) => ({ color, text: `${name}: ${number(percent, 1)}%, ${count.toLocaleString('en-US')} ${counted}` })),
    columns: [{ id: 'name', label: GROUPS.find(([id]) => id === group)[1] }, { id: 'count', label: `Number of ${counted}`, digits: 0, number: true }, { id: 'percent', label: 'Share', unit: '%', digits: 1, number: true }], rows,
  }
}

export function ChartsPage() {
  const { view, setView, params, run: runInfo, isGrid } = useViewState()
  const { run, region, period, cell } = view
  const runs = useRuns()
  const choices = useChartChoices(params)
  const { source, type, vars, x, y, variable, group, bins, minutes } = choices
  const live = source === 'sensors'
  const { types, variables: allowed, overTime } = SOURCES[source]
  const variableOptions = allowed.map((id) => [id, VARIABLES[id].label])
  const [paused, setPaused] = useState(false)
  const [asTable, setAsTable] = useState(false)
  const area = useRef(null)

  const kind = KINDS[type]
  const variables = { time: vars, pairs: [x, y], values: [variable], groups: ['power_kw'] }[kind]
  const query = useChartSeries(
    live
      ? { source: 'sensors', kind, variables, minutes }
      : { source: run, kind, variables, region, period, group_by: kind === 'groups' ? group : undefined, cell: kind === 'time' ? cell : undefined },
    live ? { refetchInterval: paused ? false : LIVE_INTERVAL, staleTime: 0 } : { enabled: Boolean(run) },
  )
  // old data can have a different shape while loading
  const { data } = query
  const ready = data?.kind === kind && String(data.variables) === String(variables) && (data.source === 'sensors') === live
    && (kind !== 'groups' || data.group_by === group)
  const place = live ? 'chimney sensors' : kind === 'time' && cell ? cell : REGION_NAMES[region]
  const when = live ? MINUTES.find(([value]) => value === minutes)[1].toLowerCase() : periodName(period)
  const counted = live ? 'readings' : isGrid ? 'cells' : 'sites'
  const chart = ready ? describe(choices, data, place, when, counted) : null
  const noRuns = !live && runs.isSuccess && !run
  const failed = !live && runs.isError ? runs : query
  const file = chart?.title.toLowerCase().replace(/[^a-z0-9.]+/g, '-')

  const plotHeight = kind === 'time' ? Math.max(420, byUnit(vars).length * 230) : 420
  const toggle = (id) => (on) => {
    const next = overTime.filter((v) => (v === id ? on : vars.includes(v)))
    if (next.length) setView({ vars: next.join(',') })
  }

  return (
    <>
      <h1>Charts</h1>
      <ControlRow label="Chart controls">
        <Select label="Show" value={source} options={SOURCE_OPTIONS} onChange={(value) => setView({ source: value })} />
        <Select label="Chart type" value={type} options={types} onChange={(value) => setView({ type: value })} />
        {kind === 'time' && (
          <fieldset className="min-w-0">
            <legend className="mb-1 text-small text-ink-soft">Variables</legend>
            <div className="flex flex-wrap gap-x-4">
              {overTime.map((id) => <Checkbox key={id} label={VARIABLES[id].label} checked={vars.includes(id)} onChange={toggle(id)} />)}
            </div>
          </fieldset>
        )}
        {kind === 'pairs' && (
          <>
            <Select label="X" value={x} options={variableOptions} onChange={(value) => setView({ x: value })} />
            <Select label="Y" value={y} options={variableOptions} onChange={(value) => setView({ y: value })} />
          </>
        )}
        {kind === 'values' && (
          <>
            <Select label="Variable" value={variable} options={variableOptions} onChange={(value) => setView({ variable: value })} />
            <div className="w-56"><Slider label="Bars" unit="" min={5} max={40} step={1} value={bins} onChange={(value) => setView({ bins: String(Math.round(value)) })} /></div>
          </>
        )}
        {kind === 'groups' && <Select label="Group by" value={group} options={GROUPS} onChange={(value) => setView({ group: value })} />}
        {live ? (
          <>
            <Select label="Time span" value={minutes} options={MINUTES} onChange={(value) => setView({ minutes: value })} />
            <Button aria-pressed={paused} onClick={() => setPaused((on) => !on)}>{paused ? 'Resume updates' : 'Pause updates'}</Button>
          </>
        ) : (
          <>
            <Select label="Region" value={region} options={ALL_REGION_OPTIONS} onChange={(value) => setView({ region: value, cell: null, source })} />
            <Select label="Period" value={period} options={PERIOD_OPTIONS} onChange={(value) => setView({ period: value })} />
            <Select label="Dataset or run" value={run} options={runOptions(runs.data?.runs)} onChange={(value) => setView({ run: value, cell: null, source })} />
          </>
        )}
      </ControlRow>

      <Panel className="flex grow flex-col">
        {failed.isError && <ErrorMessage error={failed.error} title="The chart couldn’t be drawn" />}
        {noRuns && <NoRuns />}
        {!failed.isError && !noRuns && !chart && <Message>Loading the chart…</Message>}
        {chart && !failed.isError && (
          <>
            <div className="mb-2 flex flex-wrap items-start justify-between gap-3">
              <h2>{chart.title}</h2>
              <div className="flex flex-wrap gap-2">
                {kind === 'time' && cell && <Button onClick={() => setView({ cell: null, source })}>Show the whole region</Button>}
                <Button aria-pressed={asTable} onClick={() => setAsTable((on) => !on)}>{asTable ? 'Show as chart' : 'Show as table'}</Button>
                <Button disabled={asTable || chart.empty} onClick={() => downloadPng(`${file}.png`, area.current, chart.title, chart.key)}>Download PNG</Button>
                <Button disabled={chart.empty} onClick={() => downloadCsv(`${file}.csv`, chart.columns, chart.rows)}>Download CSV</Button>
              </div>
            </div>
            {type === 'regression' && data.fit && <FitText data={data} x={x} y={y} />}
            {chart.empty && (
              <Message title={live ? 'No readings in this time span' : 'Nothing to show'}>
                {live
                  ? 'Start the simulated sensors with “scpp serve --demo-sensors”, or choose a longer time span.'
                  : 'There are no values for this choice. Pick another region, variable or run.'}
              </Message>
            )}
            {!chart.empty && asTable && (
              <Table
                caption={chart.title} maxHeight="60vh" rowKey={(_, index) => index} rows={chart.rows}
                columns={chart.columns.map((c) => ({ key: c.id, label: c.label, unit: c.unit, align: c.number ? 'right' : 'left', render: c.number ? (row) => number(row[c.id], c.digits) : data.minutes ? (row) => time(row[c.id]) : undefined }))}
              />
            )}
            {!chart.empty && !asTable && (
              <div ref={area} className="relative grow" style={{ minHeight: plotHeight }}>
                <div className="sm:absolute sm:inset-0 max-sm:h-(--plot)" style={{ '--plot': `${plotHeight}px` }}>{chart.plot}</div>
              </div>
            )}
            <p className="mt-3 text-small text-ink-soft">{live ? <LiveNote data={data} paused={paused} at={query.dataUpdatedAt} /> : (
              <>
                Source: {runInfo?.source_description}. {ORIGINS[data.data_origin]}.
                {kind === 'time' && !cell && ` Each point is the average of all ${counted} in the region.`}
                {kind === 'groups' && isGrid && ' Shares count map cells of about equal size.'}
              </>
            )}</p>
          </>
        )}
      </Panel>
    </>
  )
}

// where the live values come from
function LiveNote({ data, paused, at }) {
  const last = data.points?.at(-1)?.label ?? null
  const silent = last && at - Date.parse(last) > 10_000 + data.step_seconds * 1000
  return (
    <>
      {data.simulated ? 'These sensors are simulated: the weather is made up, and the plant values follow from it through the model. ' : ''}
      {silent && `No new readings since ${time(last)}. `}
      {paused ? 'Updates are paused.' : 'Updates every 2 seconds.'}
      {data.step_seconds > 1 && ` Each point is the average of ${data.step_seconds} seconds.`}
    </>
  )
}

function FitText({ data, x, y }) {
  const { slope, intercept, r2, n } = data.fit
  const precise = (value) => Number(value.toPrecision(3)).toLocaleString('en-US', { maximumSignificantDigits: 3 })
  return (
    <div className="mb-2">
      <p className="tabular-nums">
        y = {precise(slope)}x {intercept < 0 ? '−' : '+'} {precise(Math.abs(intercept))}, R² = {number(r2, 3)}, {n.toLocaleString('en-US')} points
      </p>
      {isCalculated(x, y) && <p>This output is calculated from this input, so the fit reflects the formula, not a discovery.</p>}
      {data.sampled && (
        <p className="text-small text-ink-soft">
          Showing {data.points.length.toLocaleString('en-US')} of {data.total.toLocaleString('en-US')} points. The line is fitted to all of them.
        </p>
      )}
    </div>
  )
}
