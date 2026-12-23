// the chart types

import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ReferenceLine, ResponsiveContainer,
  Scatter, ScatterChart, Tooltip, XAxis, YAxis,
} from 'recharts'
import { SERIES_COLORS } from '../../lib/colorScale.js'
import { number, time, withUnit } from '../../lib/format.js'
import { byUnit, nameWithUnit, VARIABLES } from './chartOptions.js'

const TICK = { fontSize: 13, fill: '#6A6156' }
const AXIS = { tick: TICK, stroke: '#6A6156', tickLine: false }
const MARGIN = { top: 12, right: 24, bottom: 28, left: 16 }
const BOX = { background: '#FBFAF6', border: '1px solid #D9D2C5', borderRadius: 4, fontSize: 13, color: '#332E28' }
const under = (value) => ({ value, position: 'insideBottom', offset: -16, fontSize: 13, fill: '#332E28' })
const beside = (value) => ({ value, angle: -90, position: 'insideLeft', style: { textAnchor: 'middle' }, fontSize: 13, fill: '#332E28' })
const format = (id) => (value) => withUnit(value, VARIABLES[id].unit, VARIABLES[id].digits)
const tick = (value) => value.toLocaleString('en-US', { maximumFractionDigits: 2 })

const TIME_AXES = {
  month: { title: 'Month', tick: (name) => name.slice(0, 3) },
  hour: { title: 'Hour of the day (UTC)', tick: (hour) => hour },
  day: { title: 'Day of the month', tick: (day) => day },
  time: { title: 'Time', tick: time },
}

export function TimePlot({ points, variables, dotted, axis }) {
  const groups = byUnit(variables)
  return (
    <div className="flex h-full flex-col">
      {groups.map((ids, index) => (
        <div key={ids[0]} className="min-h-[220px] flex-1">
          <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 600, height: 300 }}>
            <LineChart data={points} margin={MARGIN} syncId="time" accessibilityLayer>
              <CartesianGrid stroke="#D9D2C5" vertical={false} />
              <XAxis dataKey="label" {...AXIS} tickFormatter={TIME_AXES[axis].tick} minTickGap={axis === 'time' ? 40 : 5} label={index === groups.length - 1 ? under(TIME_AXES[axis].title) : undefined} />
              <YAxis {...AXIS} width={76} tickFormatter={tick} domain={['auto', 'auto']} label={beside(ids.length === 1 ? nameWithUnit(ids[0]) : VARIABLES[ids[0]].unit)} />
              <Tooltip contentStyle={BOX} labelFormatter={axis === 'time' ? time : undefined} formatter={(value, name, item) => [format(item.dataKey)(value), name]} isAnimationActive={false} />
              {ids.length > 1 && <Legend verticalAlign="top" />}
              {ids.map((id) => (
                <Line
                  key={id} dataKey={id} name={VARIABLES[id].label} stroke={SERIES_COLORS[variables.indexOf(id) % SERIES_COLORS.length]}
                  strokeWidth={2} strokeDasharray={dotted ? '2 5' : undefined} strokeLinecap="round" connectNulls={false}
                  dot={dotted ? { r: axis === 'time' ? 2 : 4, strokeDasharray: '0', strokeWidth: 0, fill: SERIES_COLORS[variables.indexOf(id) % SERIES_COLORS.length] } : false}
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      ))}
    </div>
  )
}

export function RegressionPlot({ points, fit, x, y }) {
  const low = Math.min(...points.map((p) => p.x))
  const high = Math.max(...points.map((p) => p.x))
  const at = (value) => ({ x: value, y: fit.intercept + fit.slope * value })
  return (
    <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 600, height: 300 }}>
      <ScatterChart margin={MARGIN} accessibilityLayer>
        <CartesianGrid stroke="#D9D2C5" />
        <XAxis type="number" dataKey="x" name={VARIABLES[x].label} domain={['auto', 'auto']} {...AXIS} tickFormatter={tick} label={under(nameWithUnit(x))} />
        <YAxis type="number" dataKey="y" name={VARIABLES[y].label} domain={['auto', 'auto']} {...AXIS} width={76} tickFormatter={tick} label={beside(nameWithUnit(y))} />
        <Tooltip contentStyle={BOX} formatter={(value, name, item) => [format(item.dataKey === 'x' ? x : y)(value), name]} isAnimationActive={false} />
        <Scatter data={points} fill="#C17A2B" fillOpacity={0.45} shape={(p) => <circle cx={p.cx} cy={p.cy} r={3} fill={p.fill} fillOpacity={0.45} />} isAnimationActive={false} />
        {fit && <ReferenceLine segment={[at(low), at(high)]} stroke="#6B4A32" strokeWidth={2} ifOverflow="hidden" />}
      </ScatterChart>
    </ResponsiveContainer>
  )
}

export function HistogramPlot({ bins, variable, counted }) {
  const digits = VARIABLES[variable].digits + 1
  const range = (bin) => `${number(bin.from, digits)} – ${number(bin.to, digits)} ${VARIABLES[variable].unit}`
  return (
    <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 600, height: 300 }}>
      <BarChart data={bins} margin={MARGIN} barCategoryGap={0} accessibilityLayer>
        <CartesianGrid stroke="#D9D2C5" vertical={false} />
        <XAxis dataKey={(bin) => (bin.from + bin.to) / 2} {...AXIS} tickFormatter={(value) => number(value, digits)} interval="preserveStartEnd" minTickGap={24} label={under(nameWithUnit(variable))} />
        <YAxis {...AXIS} width={76} allowDecimals={false} label={beside(`Number of ${counted}`)} />
        <Tooltip contentStyle={BOX} labelFormatter={(_, items) => (items?.[0] ? range(items[0].payload) : '')} formatter={(value) => [`${value} ${counted}`, 'Count']} isAnimationActive={false} cursor={{ fill: '#E6DCCF' }} />
        <Bar dataKey="count" fill="#6B4A32" stroke="#FBFAF6" strokeWidth={1} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function PiePlot({ slices, counted }) {
  return (
    <div className="flex h-full flex-col gap-4 sm:flex-row sm:items-center">
      <div className="min-h-[280px] flex-1 sm:h-full">
        <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 400, height: 300 }}>
          <PieChart accessibilityLayer>
            <Pie data={slices} dataKey="count" nameKey="name" outerRadius="80%" startAngle={90} endAngle={-270} stroke="#FBFAF6" strokeWidth={2} isAnimationActive={false}
              label={({ payload, x, y, textAnchor }) => payload.share < 0.03 ? <g /> : (
                <text x={x} y={y} textAnchor={textAnchor} dominantBaseline="central" fontSize={15} fill="#332E28">{number(payload.share * 100, 0)}%</text>
              )} labelLine={false}>
              {slices.map((slice) => <Cell key={slice.key} fill={slice.color} />)}
            </Pie>
            <Tooltip contentStyle={BOX} formatter={(value, name) => [`${value} ${counted}`, name]} isAnimationActive={false} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <table className="shrink-0 text-left sm:mr-8">
        <caption className="sr-only">Slices</caption>
        <tbody>
          {slices.map((slice) => (
            <tr key={slice.key}>
              <td className="py-1 pr-2"><span className="block size-4 border border-line" style={{ background: slice.color }} /></td>
              <th scope="row" className="py-1 pr-6 font-normal">{slice.name}</th>
              <td className="py-1 pr-4 text-right font-semibold">{number(slice.share * 100, 1)}%</td>
              <td className="py-1 text-right text-ink-soft">{slice.count.toLocaleString('en-US')} {counted}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
