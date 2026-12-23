// start runs, sensor status and turbine brake

import { useState } from 'react'
import { Link } from 'react-router'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useAudit, useCommands, useDatasets, useLiveReadings, useModels, useRuns, useSendCommand, useStartRun } from '../../api/queries.js'
import { useViewState } from '../../app/viewState.js'
import { Button, Panel, Select, Table, TextField } from '../../components/controls.jsx'
import { ErrorMessage, Message } from '../../components/Message.jsx'
import { dateTime, number, ORIGINS, time, withUnit } from '../../lib/format.js'

const SIGNALS = {
  turbine_rpm: { label: 'Turbine speed', unit: 'rpm', digits: 0, station: 'turbine_hub' },
  base_temperature: { label: 'Chimney base temperature', unit: '°C', digits: 1, station: 'chimney_base', field: 'temperature_c' },
  pressure_drop_pa: { label: 'Pressure drop', unit: 'Pa', digits: 0, station: 'chimney_base' },
  outside_temperature: { label: 'Outside temperature', unit: '°C', digits: 1, station: 'collector_perimeter', field: 'temperature_c' },
  wind_speed_ms: { label: 'Wind', unit: 'm/s', digits: 1, station: 'collector_perimeter' },
  irradiance_w_m2: { label: 'Solar radiation', unit: 'W/m²', digits: 0, station: 'collector_perimeter' },
  air_speed_ms: { label: 'Air speed', unit: 'm/s', digits: 2, station: 'chimney_base' },
  power_kw: { label: 'Power', unit: 'kW', digits: 1, station: 'turbine_hub' },
}
const STATIONS = { turbine_hub: 'Turbine', chimney_base: 'Chimney base', collector_perimeter: 'Collector edge' }
const COMMANDS = { brake: 'Engage brake', release_brake: 'Release brake' }
const DELIVERY = { acknowledged: 'Confirmed by the turbine', delivered: 'Sent, waiting for the turbine', failed: 'Not delivered' }
const EVENTS = {
  'simulation.started': 'Run started', 'simulation.completed': 'Run finished', 'simulation.failed': 'Run failed',
  'sensor.connected': 'Sensor connected', 'sensor.disconnected': 'Sensor disconnected',
  'control_command.delivered': 'Command sent', 'control_command.acknowledged': 'Command confirmed',
  'control_command.failed': 'Command not delivered', 'control_command.rejected': 'Command refused',
  'telemetry.rejected': 'Reading refused', 'configuration.saved': 'Settings saved',
}
const RUN_STATUS = { completed: 'Finished', running: 'Running', failed: 'Failed' }

function StartRun() {
  const datasets = useDatasets()
  const models = useModels()
  const runs = useRuns()
  const start = useStartRun()
  const [form, setForm] = useState({ dataset_id: 'satellite_grid_2025', model_id: 'manzanares', grid_distance_source: 'computed' })
  const set = (name) => (value) => setForm((previous) => ({ ...previous, [name]: value }))
  if (datasets.isError || models.isError) return <ErrorMessage error={datasets.error ?? models.error} />
  if (!datasets.data || !models.data) return <Message>Loading the choices…</Message>
  const runnable = datasets.data.datasets.filter((d) => d.runnable)
  const dataset = runnable.find((d) => d.dataset_id === form.dataset_id)
  const usable = (d) => models.data.models.filter((m) => !m.inputs.weather.some((name) => d.absent_columns.includes(name)))
  const fits = usable(dataset)
  const chosen = models.data.models.find((m) => m.model_id === form.model_id)
  const running = runs.data?.runs.find((run) => run.status === 'running')
  const chooseDataset = (id) => {
    const next = runnable.find((d) => d.dataset_id === id)
    const keeps = usable(next).some((m) => m.model_id === form.model_id)
    setForm({ dataset_id: id, model_id: keeps ? form.model_id : models.data.default, grid_distance_source: next.grid_distance_source })
  }
  return (
    <form
      className="grid gap-3 sm:grid-cols-2"
      onSubmit={(event) => {
        event.preventDefault()
        start.mutate(form)
      }}
    >
      <Select label="Dataset" value={form.dataset_id} onChange={chooseDataset} className="sm:col-span-2"
        hint={dataset.data_origin === 'SYNTHETIC' ? 'Made-up data for tests, not measurements.' : undefined}
        options={runnable.map((d) => [d.dataset_id, d.title])} />
      <Select label="Model" value={form.model_id} onChange={set('model_id')} options={fits.map((m) => [m.model_id, m.name])} />
      <Select label="Power line distance" value={form.grid_distance_source} onChange={set('grid_distance_source')}
        disabled={dataset.grid_distance_source === 'computed'}
        options={[['dataset', 'From the dataset'], ['computed', 'Measured to the drawn lines']]} />
      <p className="text-small text-ink-soft sm:col-span-2">{chosen.description}</p>
      <div className="sm:col-span-2">
        <Button kind="primary" type="submit" disabled={start.isPending || Boolean(running)}>{running ? 'A run is in progress' : 'Start run'}</Button>
      </div>
      {start.isError && <div className="-mx-4 -mb-2 sm:col-span-2"><ErrorMessage error={start.error} title="The run didn’t start" /></div>}
    </form>
  )
}

function RunList() {
  const runs = useRuns()
  const { view, setView } = useViewState()
  if (runs.isError) return <ErrorMessage error={runs.error} />
  if (!runs.data) return <Message>Loading runs…</Message>
  if (!runs.data.runs.length) return <Message title="No runs yet">Choose a dataset above and press Start run.</Message>
  return (
    <Table
      caption="Runs, newest first" maxHeight={360} rows={runs.data.runs} rowKey={(row) => row.run_id}
      columns={[
        {
          key: 'source_description', label: 'Data',
          render: (row) => <span className="block py-1">{row.source_description}<span className="block text-ink-soft">{ORIGINS[row.data_origin]}</span></span>,
        },
        { key: 'status', label: 'Status', render: (row) => (
          <span title={row.error_summary ?? undefined}>
            {RUN_STATUS[row.status]}{row.status === 'running' && row.progress !== null && ` ${Math.round(row.progress * 100)}%`}
            {row.error_summary && <span className="block max-w-60 whitespace-normal text-ink-soft">{row.error_summary}</span>}
          </span>
        ) },
        { key: 'started_at', label: 'Started', render: (row) => dateTime(row.started_at) },
        {
          key: 'use', label: 'In the app',
          render: (row) => row.status !== 'completed' ? '–' : row.run_id === view.run
            ? <span>Shown, <Link to={{ pathname: '/', search: `run=${row.run_id}` }}>open map</Link></span>
            : <button type="button" className="text-accent underline underline-offset-2" onClick={() => setView({ run: row.run_id, cell: null })}>Show this run</button>,
        },
      ]}
    />
  )
}

function Brake({ latest }) {
  const [token, setToken] = useState('')
  const send = useSendCommand()
  const commands = useCommands()
  const last = commands.data?.commands[0]
  const engaged = latest?.brake_engaged
  const order = (command) => send.mutate({ command, token })
  const locked = send.error?.code === 'unauthorized' || token !== ''
  return (
    <Panel title="Turbine brake">
      <p>
        {latest ? <>The brake is <strong>{engaged ? 'engaged' : 'released'}</strong>. The turbine turns at {withUnit(latest.turbine_rpm, 'rpm', 0)}.</> : 'No turbine sensor has reported yet. Start the backend with “scpp serve --demo-sensors”.'}
      </p>
      <div className="my-3 flex flex-wrap gap-3">
        <Button kind="danger" disabled={send.isPending} onClick={() => order('brake')}>Engage brake</Button>
        <Button disabled={send.isPending} onClick={() => order('release_brake')}>Release brake</Button>
      </div>
      {locked && <TextField label="Command token, set on the backend" type="password" autoComplete="off" value={token} onChange={setToken} className="mb-3 max-w-xs" />}
      {send.isError && <div className="-mx-4"><ErrorMessage error={send.error} title="The command wasn’t sent" /></div>}
      {last && <p className="text-small text-ink-soft">Last command: {COMMANDS[last.command].toLowerCase()}, {time(last.issued_at)}. {DELIVERY[last.status]}.</p>}
    </Panel>
  )
}

function LiveChart({ readings, connected }) {
  const [signal, setSignal] = useState('turbine_rpm')
  const { label, unit, digits, station, field = signal } = SIGNALS[signal]
  const points = readings.filter((r) => r.station === station).map((r) => ({ at: r.observed_at, value: r[field] })).reverse()
  return (
    <Panel title="Live chimney sensors" actions={<Select label="Reading" value={signal} onChange={setSignal} options={Object.entries(SIGNALS).map(([id, s]) => [id, s.label])} />}>
      {points.length === 0 ? (
        <Message title="No readings from this sensor">Start them with “scpp serve --demo-sensors” in the backend folder.</Message>
      ) : (
        <ResponsiveContainer width="100%" height={260} initialDimension={{ width: 500, height: 260 }}>
          <LineChart data={points} margin={{ top: 8, right: 16, bottom: 4, left: 8 }} accessibilityLayer>
            <CartesianGrid stroke="#D9D2C5" vertical={false} />
            <XAxis dataKey="at" tickFormatter={time} tick={{ fontSize: 13, fill: '#6A6156' }} tickLine={false} minTickGap={48} />
            <YAxis width={64} tick={{ fontSize: 13, fill: '#6A6156' }} tickLine={false} domain={signal === 'turbine_rpm' ? [0, 'auto'] : ['auto', 'auto']}
              label={{ value: `${label} (${unit})`, angle: -90, position: 'insideLeft', style: { textAnchor: 'middle' }, fontSize: 13, fill: '#332E28' }} />
            <Tooltip labelFormatter={time} formatter={(value) => [withUnit(value, unit, digits), label]} isAnimationActive={false}
              contentStyle={{ background: '#FBFAF6', border: '1px solid #D9D2C5', borderRadius: 4, fontSize: 13 }} />
            <Line dataKey="value" stroke="#6B4A32" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls={false} />
          </LineChart>
        </ResponsiveContainer>
      )}
      <p role="status" className="mt-2 text-small text-ink-soft">
        {points.length > 0 && readings[0].simulated && 'These sensors are simulated, not real measurements. '}
        {!connected && 'The live connection is off. It comes back by itself when the simulator runs again.'}
      </p>
    </Panel>
  )
}

const reading = (key, label, unit, digits) => ({ key, label, unit, align: 'right', render: (row) => number(row[key], digits) })

function Activity() {
  const audit = useAudit()
  if (audit.isError) return <ErrorMessage error={audit.error} />
  if (!audit.data) return <Message>Loading activity…</Message>
  if (!audit.data.events.length) return <Message>Nothing has happened yet. Start a run to see it here.</Message>
  return (
    <ul className="max-h-60 overflow-y-auto" tabIndex={0} aria-label="Recent activity">
      {audit.data.events.map((event) => (
        <li key={event.audit_id} className="flex justify-between gap-4 border-b border-line py-1">
          <span>{EVENTS[event.event_type] ?? event.event_type}</span>
          <span className="text-small text-ink-soft tabular-nums">{dateTime(event.occurred_at)}</span>
        </li>
      ))}
    </ul>
  )
}

export function OperationsPage() {
  const query = useLiveReadings()
  const readings = query.data?.readings ?? []
  return (
    <>
      <h1>Operations</h1>
      <div className="grid gap-4 min-[900px]:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-4">
          <Panel title="Start a run"><StartRun /></Panel>
          <Panel title="Runs"><RunList /></Panel>
          <Panel title="Recent activity"><Activity /></Panel>
        </div>
        <div className="flex min-w-0 flex-col gap-4">
          {query.isError ? <Panel><ErrorMessage error={query.error} /></Panel> : (
            <>
              <Brake latest={readings.find((r) => r.station === 'turbine_hub')} />
              <LiveChart readings={readings} connected={query.connected} />
              <Panel title="Latest readings">
                <Table
                  caption="Latest sensor readings" rows={readings.slice(0, 50)} rowKey={(row) => row.telemetry_id} maxHeight={320}
                  columns={[
                    { key: 'observed_at', label: 'Time', render: (row) => time(row.observed_at) },
                    { key: 'station', label: 'Station', render: (row) => STATIONS[row.station] },
                    reading('temperature_c', 'Temperature', '°C', 1), reading('pressure_drop_pa', 'Pressure drop', 'Pa', 0),
                    reading('wind_speed_ms', 'Wind', 'm/s', 1), reading('relative_humidity_pct', 'Humidity', '%', 0), reading('irradiance_w_m2', 'Radiation', 'W/m²', 0),
                    reading('air_speed_ms', 'Air speed', 'm/s', 2), reading('turbine_rpm', 'Turbine', 'rpm', 0), reading('power_kw', 'Power', 'kW', 1),
                  ]}
                />
              </Panel>
            </>
          )}
        </div>
      </div>
    </>
  )
}
