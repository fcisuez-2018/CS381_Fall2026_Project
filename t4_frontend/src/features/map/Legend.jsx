// color legend

import { legendRows, NO_VALUE_COLOR } from '../../lib/colorScale.js'
import { digitsForBreaks, METRICS, number } from '../../lib/format.js'

const HATCH = 'repeating-linear-gradient(135deg, rgb(51 46 40 / 0.5) 0 1px, transparent 1px 5px)'

export function Legend({ metric, breaks }) {
  const { label, unit, digits } = METRICS[metric]
  const places = digitsForBreaks(breaks, digits)
  return (
    <div className="border border-ink bg-white text-small sm:absolute sm:right-3 sm:bottom-6 sm:z-[500] sm:w-52">
      <p className="bg-ink px-2 py-1 font-semibold text-white">
        {label} ({unit === '°' ? 'degrees' : unit}), red is highest
      </p>
      <ul className="tabular-nums max-sm:grid max-sm:grid-flow-col max-sm:grid-cols-2 max-sm:grid-rows-5">
        {legendRows(breaks, (value) => number(value, places)).map((row) => (
          <Row key={row.color} style={{ background: row.color }}>
            {row.label}
          </Row>
        ))}
        <Row style={{ backgroundImage: HATCH }}>Fails a site rule</Row>
        <Row style={{ background: NO_VALUE_COLOR }}>No value</Row>
      </ul>
    </div>
  )
}

function Row({ style, children }) {
  return (
    <li className="flex items-center border-t border-line">
      <span className="h-5 w-8 shrink-0 border-r border-line" style={style} />
      <span className="px-2">{children}</span>
    </li>
  )
}
