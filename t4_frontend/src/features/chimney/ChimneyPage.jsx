// chimney page

import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { useMaterials, useMidday, useSolve } from '../../api/queries.js'
import { useViewState } from '../../app/viewState.js'
import { Button, Checkbox, Panel, Select, Slider } from '../../components/controls.jsx'
import { ErrorMessage, Message } from '../../components/Message.jsx'
import { PERIOD_OPTIONS } from '../../components/options.js'
import { number, periodName, withUnit } from '../../lib/format.js'
import { CrossSection } from './CrossSection.jsx'
import { airColor, illustrativeRpm, plantShape } from './shape.js'

const Scene = lazy(() => import('./Scene.jsx'))

const DEFAULT = { height: 194.6, radius: 5.08, collector: 122, material: 'concrete', cover: 'glass', irradiance: 1000, air: 20 }
const MONTHS = PERIOD_OPTIONS.filter(([value]) => value !== 'annual')

const hasWebGl = (() => {
  let known
  return () => (known ??= Boolean(document.createElement('canvas').getContext('webgl2')))
})()

const prefersStill = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

// waits until the value stops changing
function useSettled(value, wait) {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), wait)
    return () => clearTimeout(timer)
  }, [value, wait])
  return settled
}

function Results({ query, base, radius }) {
  const result = query.data?.result
  if (query.isError) return <ErrorMessage error={query.error} title="The result couldn’t be calculated" />
  const change = result && base ? result.net_scpp_output_kw - base.net_scpp_output_kw : null
  const rows = [
    ['Air speed', withUnit(result?.air_velocity_m_s ?? null, 'm/s', 2)],
    ['Temperature rise', withUnit(result?.collector_dt_k ?? null, 'K', 2)],
    ['Air flow', withUnit(result?.mass_flow_rate_kg_s ?? null, 'kg/s', 0)],
    ['Pressure difference', withUnit(result?.buoyancy_pressure_pa ?? null, 'Pa', 1)],
    ['Illustrative turbine speed', result ? withUnit(illustrativeRpm(result.air_velocity_m_s, plantShape({ height: 1, collector: 1, radius }).bladeRadius), 'rpm', 0) : '–'],
  ]
  return (
    <div aria-live="polite">
      <p className="text-small text-ink-soft">Electric power</p>
      <p className="text-result font-semibold tabular-nums">{withUnit(result?.net_scpp_output_kw ?? null, 'kW', 2)}</p>
      <p className="min-h-[18px] text-small text-ink-soft tabular-nums">
        {change !== null && (Math.abs(change) < 0.005 ? 'Same as the default design' : `${change > 0 ? '+' : '−'}${number(Math.abs(change), 2)} kW compared with the default design`)}
      </p>
      <dl className="mt-2 grid grid-cols-[1fr_auto]">
        {rows.map(([name, value]) => (
          <div key={name} className="contents">
            <dt className="border-b border-line py-1">{name}</dt>
            <dd className="border-b border-line py-1 text-right font-semibold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

// midday weather of a map cell
function CellWeather({ onUse }) {
  const { view, params } = useViewState()
  const [open, setOpen] = useState(false)
  const [month, setMonth] = useState('6')
  const midday = useMidday()
  const use = () => midday.mutate({ run_id: view.run, cell: view.cell, month }, { onSuccess: (weather) => onUse(weather) })
  if (!open) return <Button onClick={() => setOpen(true)}>Use weather from a map cell</Button>
  return (
    <div className="rounded-sm border border-line p-3">
      {view.cell ? (
        <>
          <p className="mb-2">Midday weather at <span className="font-semibold">{view.cell}</span></p>
          <div className="flex flex-wrap items-end gap-3">
            <Select label="Month" value={month} options={MONTHS} onChange={setMonth} />
            <Button disabled={midday.isPending} onClick={use}>Use this weather</Button>
          </div>
          {midday.isError && <div className="-mx-4"><ErrorMessage error={midday.error} title="The weather couldn’t be loaded" /></div>}
          <p role="status" className="mt-2 text-small">
            {midday.data && `Set to ${number(midday.data.G_irrad, 0)} W/m² and ${number(midday.data.T_air_c, 1)} °C: the sunniest hour of an average day in ${periodName(String(midday.data.month))}, from ${String(midday.data.hour_utc).padStart(2, '0')}:00 UTC.`}
          </p>
        </>
      ) : (
        <p>No cell is selected. <Link to={{ pathname: '/', search: params.toString() }}>Choose one on the map</Link>, then come back.</p>
      )}
    </div>
  )
}

function AirKey() {
  const steps = [0, 9, 18, 27, 36, 45]
  return (
    <div className="absolute bottom-2 left-2 rounded-sm border border-line bg-panel px-2 py-1 text-small">
      <p>Air temperature rise</p>
      <div className="flex items-center gap-1 tabular-nums">
        0
        {steps.map((k) => <span key={k} className="h-3 w-5" style={{ background: airColor(k) }} />)}
        45 K
      </div>
    </div>
  )
}

export default function ChimneyPage() {
  const [design, setDesign] = useState(DEFAULT)
  const [options, setOptions] = useState(() => ({ cutaway: true, air: true, labels: true, moving: !prefersStill(), pace: 1 }))
  const scene = useRef(null)
  const materials = useMaterials()
  const query = useSolve(useSettled(design, 120))
  const base = useSolve(DEFAULT)
  const set = (name) => (value) => setDesign((previous) => ({ ...previous, [name]: value }))
  const option = (name) => (value) => setOptions((previous) => ({ ...previous, [name]: value }))
  const names = (list) => list?.map((item) => [item.id, item.label]) ?? []
  const result = query.data?.result
  const webgl = hasWebGl()

  return (
    <>
      <h1>Chimney</h1>
      <div className="flex grow flex-col gap-4 min-[900px]:flex-row">
        <div className="flex min-w-0 flex-col gap-2 min-[900px]:sticky min-[900px]:top-4 min-[900px]:h-[calc(100dvh-140px)] min-[900px]:min-h-[520px] min-[900px]:grow">
          <div className="relative h-[62dvh] min-h-[380px] overflow-hidden rounded-sm border border-line bg-page min-[900px]:h-auto min-[900px]:grow">
            <div className="absolute inset-0">
              {webgl ? (
                <Suspense fallback={<div className="p-4"><Message>Loading the model…</Message></div>}>
                  <Scene ref={scene} design={design} result={result} options={options} />
                </Suspense>
              ) : (
                <CrossSection design={design} result={result} options={options} />
              )}
            </div>
            {options.air && <AirKey />}
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
            {webgl && (
              <div role="group" aria-label="Camera" className="flex flex-wrap gap-2">
                <Button onClick={() => scene.current?.show('whole')}>Whole plant</Button>
                <Button onClick={() => scene.current?.show('turbine')}>Turbine</Button>
                <Button onClick={() => scene.current?.show('roof')}>Under the roof</Button>
              </div>
            )}
            {webgl && (
              <div role="group" aria-label="Motion" className="flex gap-2">
                <Button onClick={() => option('moving')(!options.moving)}>{options.moving ? 'Pause' : 'Play'}</Button>
                <Button aria-pressed={options.pace === 3} onClick={() => option('pace')(options.pace === 3 ? 1 : 3)}>Speed: {options.pace}x</Button>
              </div>
            )}
            {webgl && <Checkbox label="Cutaway" checked={options.cutaway} onChange={option('cutaway')} />}
            <Checkbox label="Show air" checked={options.air} onChange={option('air')} />
            <Checkbox label="Show labels" checked={options.labels} onChange={option('labels')} />
          </div>
          <p className="text-small text-ink-soft">
            {!webgl && 'This browser can’t show 3D, so this is a side view. '}
            Roof height enlarged for visibility, and the air under it moves faster than in reality. The desert around the plant is decoration.
          </p>
        </div>

        <div className="flex min-w-0 flex-col gap-4 min-[900px]:w-[340px] min-[900px]:shrink-0">
          <Panel title="Results" className="min-[900px]:sticky min-[900px]:top-4 min-[900px]:z-10"><Results query={query} base={base.data?.result} radius={design.radius} /></Panel>
          <Panel title="Design" actions={<Button onClick={() => setDesign(DEFAULT)}>Reset</Button>}>
            <div className="flex flex-col gap-4">
              <Slider label="Chimney height" unit="m" min={50} max={500} step={0.1} digits={1} value={design.height} onChange={set('height')} hint="A taller chimney pulls harder." />
              <Slider label="Chimney radius" unit="m" min={2} max={10} step={0.01} digits={2} value={design.radius} onChange={set('radius')} hint="Changes air speed and temperature. In this model, power stays nearly the same." />
              <Slider label="Collector radius" unit="m" min={50} max={250} step={1} value={design.collector} onChange={set('collector')} hint="A bigger roof collects more heat." />
              {materials.isError ? <ErrorMessage error={materials.error} /> : (
                <>
                  <Select label="Chimney material" value={design.material} options={names(materials.data?.chimney_materials)} onChange={set('material')} hint="Affects how much heat escapes through the wall." />
                  <Select label="Roof cover" value={design.cover} options={names(materials.data?.roof_covers)} onChange={set('cover')} hint="Clearer covers let in more sunlight." />
                </>
              )}
            </div>
          </Panel>
          <Panel title="Weather">
            <div className="flex flex-col gap-4">
              <Slider label="Solar radiation" unit="W/m²" min={0} max={1100} step={10} value={design.irradiance} onChange={set('irradiance')} />
              <Slider label="Air temperature" unit="°C" min={0} max={50} step={0.5} digits={1} value={design.air} onChange={set('air')} />
              <CellWeather onUse={(weather) => setDesign((previous) => ({ ...previous, irradiance: Math.min(1100, weather.G_irrad), air: Math.min(50, Math.max(0, weather.T_air_c)) }))} />
            </div>
          </Panel>
        </div>
      </div>
      <p className="max-w-[75ch] text-small text-ink-soft">
        The model assumes steady conditions, with no heat stored in the ground and no wind. The material values are typical figures, not measurements.
      </p>
    </>
  )
}
