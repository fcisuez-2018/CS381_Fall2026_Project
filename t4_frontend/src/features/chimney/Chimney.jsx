// the tower

import { Instance, Instances } from '@react-three/drei'
import { useEffect, useMemo } from 'react'
import * as THREE from 'three'
import { concreteRings, cutFaces, isCutAway, steelPanels, turned, useGeometry } from './geometry.js'
import { ROOF_CENTER, wallProfile } from './shape.js'

const LOOKS = {
  steel: { color: '#AEB6BA', metalness: 0.75, roughness: 0.36, pattern: steelPanels, cut: '#7E868A' },
  concrete: { color: '#BDB7AB', metalness: 0, roughness: 0.95, pattern: concreteRings, cut: '#99938A' },
  fabric: { color: '#F1EDE2', metalness: 0, roughness: 0.8, cut: '#CFC9BB' },
  steel_insulated: { color: '#C9CED0', metalness: 0.55, roughness: 0.42, pattern: steelPanels, cut: '#7E868A' },
}

function Wall({ shape, cut, offset, look, map }) {
  const geometry = useGeometry(() => turned(wallProfile(shape, offset), cut), [shape, cut, offset])
  return (
    <mesh geometry={geometry} castShadow receiveShadow>
      <meshStandardMaterial key={map?.uuid ?? 'plain'} color={look.color} metalness={look.metalness} roughness={look.roughness} map={map} side={THREE.DoubleSide} />
    </mesh>
  )
}

// flat ring on top or bottom of the wall
function Rim({ shape, cut, inner, outer, bottom, color }) {
  const geometry = useGeometry(() => {
    const pick = (offset) => (bottom ? wallProfile(shape, offset)[0] : wallProfile(shape, offset).at(-1))
    return turned([pick(inner), pick(outer)], cut)
  }, [shape, cut, inner, outer, bottom])
  return (
    <mesh geometry={geometry}>
      <meshStandardMaterial color={color} roughness={0.8} side={THREE.DoubleSide} />
    </mesh>
  )
}

function CutFaces({ shape, inner, outer, color }) {
  const geometry = useGeometry(() => cutFaces(shape, inner, outer), [shape, inner, outer])
  return (
    <mesh geometry={geometry}>
      <meshStandardMaterial color={color} roughness={0.85} side={THREE.DoubleSide} />
    </mesh>
  )
}

// support rings
function Hoops({ shape, cut }) {
  const outside = shape.radius + shape.wall
  const geometry = useGeometry(() => {
    const size = shape.wall * 0.45
    const circle = Array.from({ length: 9 }, (_, i) => [
      outside + size * Math.cos((i / 8) * Math.PI * 2), size * Math.sin((i / 8) * Math.PI * 2),
    ])
    return turned(circle, cut)
  }, [outside, shape.wall, cut])
  const count = Math.max(2, Math.round((shape.height - shape.baseTop) / 8) + 1)
  const step = (shape.height - shape.baseTop) / (count - 1)
  return (
    <Instances key={`${count}-${geometry.uuid}`} limit={count} geometry={geometry} frames={1} castShadow>
      <meshStandardMaterial color="#8B8272" roughness={0.6} side={THREE.DoubleSide} />
      {Array.from({ length: count }, (_, i) => <Instance key={i} position={[0, shape.baseTop + i * step, 0]} />)}
    </Instances>
  )
}

// columns under the chimney
function Columns({ shape, cut }) {
  const r = shape.mouth - 0.2
  const angles = Array.from({ length: 12 }, (_, i) => ((i + 0.5) / 12) * Math.PI * 2).filter((a) => !(cut && isCutAway(a)))
  return angles.map((a) => (
    <mesh key={a} position={[r * Math.sin(a), ROOF_CENTER / 2, r * Math.cos(a)]} castShadow>
      <cylinderGeometry args={[0.35, 0.45, ROOF_CENTER, 12]} />
      <meshStandardMaterial color="#99938A" roughness={0.9} />
    </mesh>
  ))
}

export function Chimney({ shape, material, cut }) {
  const look = LOOKS[material]
  const map = useMemo(() => look.pattern?.() ?? null, [look])
  useEffect(() => () => map?.dispose(), [map])
  const { wall } = shape
  const layered = material === 'steel_insulated'
  const inside = { ...look, color: material === 'concrete' ? '#A8A296' : look.color }

  return (
    <group>
      <Wall shape={shape} cut={cut} offset={0} look={inside} map={null} />
      <Wall shape={shape} cut={cut} offset={wall} look={look} map={map} />
      <Rim shape={shape} cut={cut} inner={0} outer={wall} color={look.cut} />
      <Rim shape={shape} cut={cut} inner={0} outer={wall} color={look.cut} bottom />
      {cut && !layered && <CutFaces shape={shape} inner={0} outer={wall} color={look.cut} />}
      {cut && layered && (
        <>
          <CutFaces shape={shape} inner={0} outer={wall * 0.25} color="#5F676B" />
          <CutFaces shape={shape} inner={wall * 0.25} outer={wall} color="#E3C486" />
        </>
      )}
      {material === 'fabric' && <Hoops shape={shape} cut={cut} />}
      <Columns shape={shape} cut={cut} />
    </group>
  )
}
