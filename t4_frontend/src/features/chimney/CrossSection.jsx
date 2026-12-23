import { airColor, plantShape, roofHeight, ROOF_CENTER, ROOF_EDGE, wallProfile } from './shape.js'

const WALLS = { steel: '#8E979B', concrete: '#A59F93', fabric: '#D8D2C3', steel_insulated: '#C9A968' }
const ROOFS = { glass: '#8FB9A0', etfe: '#B9C3C5', polycarbonate: '#CFCABC' }

// 2d view if there is no webgl
export function CrossSection({ design, result, options }) {
  const shape = plantShape(design)
  const { collector, height, mouth, turbineY, bladeRadius } = shape
  const width = collector * 2.5
  const tall = height * 1.12 + 20
  const text = Math.max(width, tall) * 0.026
  const y = (value) => height * 1.08 - value
  const side = (sign) =>
    [...wallProfile(shape), ...wallProfile(shape, shape.wall).reverse()].map(([r, h]) => `${sign * r},${y(h)}`).join(' ')
  const rise = result?.collector_dt_k ?? 0
  const line = { stroke: '#332E28', strokeWidth: 1, vectorEffect: 'non-scaling-stroke' }
  const arrow = (x1, y1, x2, y2, heat) => (
    <line key={`${x1}-${y1}`} x1={x1} y1={y1} x2={x2} y2={y2} stroke={airColor(rise * heat)} strokeWidth={3} vectorEffect="non-scaling-stroke" markerEnd="url(#head)" />
  )
  const label = (name, x, h, dx, up = 0) => (
    <g key={name}>
      <line x1={x} y1={y(h)} x2={x + dx} y2={y(h) - up} {...line} />
      <text x={x + dx + Math.sign(dx) * text * 0.3} y={y(h) - up * 1.35} fontSize={text} fill="#332E28" dominantBaseline="central" textAnchor={dx === 0 ? 'middle' : dx > 0 ? 'start' : 'end'}>{name}</text>
    </g>
  )
  return (
    <svg viewBox={`${-width / 2} 0 ${width} ${tall}`} className="size-full" role="img"
      aria-label={`Side view of the plant: chimney ${Math.round(height)} m high, collector ${Math.round(collector)} m in radius`}>
      <defs>
        <marker id="head" viewBox="0 0 6 6" refX="3" refY="3" markerWidth="4" markerHeight="4" orient="auto"><path d="M0 0 6 3 0 6z" fill="context-stroke" /></marker>
      </defs>
      <rect x={-width * 4} y={y(0)} width={width * 8} height={tall} fill="#D9C6A3" />
      <rect x={-collector} y={y(0)} width={collector * 2} height={3} fill="#5B4F43" />
      {[-1, 1].map((sign) => (
        <g key={sign}>
          <line x1={sign * collector} y1={y(ROOF_EDGE)} x2={sign * mouth} y2={y(ROOF_CENTER)} stroke={ROOFS[design.cover]} strokeWidth={4} vectorEffect="non-scaling-stroke" />
          <line x1={sign * collector} y1={y(ROOF_EDGE)} x2={sign * collector} y2={y(0)} {...line} />
          <polygon points={side(sign)} fill={WALLS[design.material]} {...line} />
        </g>
      ))}
      <line x1={-bladeRadius} y1={y(turbineY)} x2={bladeRadius} y2={y(turbineY)} stroke="#332E28" strokeWidth={4} vectorEffect="non-scaling-stroke" />
      <line x1={0} y1={y(turbineY)} x2={0} y2={y(0)} {...line} />
      {options.air && design.irradiance > 0 && [
        ...[-1, 1].flatMap((sign) => [0.9, 0.6, 0.3].map((share) => {
          const r = mouth + (collector - mouth) * share
          const h = roofHeight(shape, r) * 0.5
          return arrow(sign * r, y(h), sign * (r - collector * 0.1), y(h), 1 - share)
        })),
        ...[0.3, 0.5, 0.7, 0.9].map((share) => arrow(0, y(height * share), 0, y(height * (share + 0.1)), 1)),
      ]}
      {options.labels && [
        label('Chimney', shape.radius, height * 0.85, width * 0.06),
        label('Turbine', bladeRadius, turbineY, width * 0.08),
        label('Collector roof', -collector * 0.7, roofHeight(shape, collector * 0.7), 0, text * 1.8),
        options.air && design.irradiance > 0 && label('Warm air', 0, height * 0.55, -width * 0.08),
      ]}
    </svg>
  )
}
