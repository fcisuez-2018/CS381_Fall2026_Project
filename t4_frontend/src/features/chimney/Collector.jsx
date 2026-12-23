// glass roof

import { Instance, Instances } from '@react-three/drei'
import * as THREE from 'three'
import { isCutAway, sweep, turned, useGeometry } from './geometry.js'
import { ROOF_CENTER, ROOF_EDGE, roofHeight } from './shape.js'

const COVERS = {
  glass: { color: '#A9CDB8', opacity: 0.36, roughness: 0.06, clearcoat: 1 },
  etfe: { color: '#EEF3F4', opacity: 0.2, roughness: 0.32, sheen: 1, sheenColor: '#FFFFFF' },
  polycarbonate: { color: '#F5F3EC', opacity: 0.68, roughness: 0.7 },
}
const RIBS = 48

function Ribs({ shape, cut }) {
  const length = shape.collector - shape.mouth
  const slope = Math.atan2(ROOF_CENTER - ROOF_EDGE, length)
  const angles = Array.from({ length: RIBS }, (_, i) => (i / RIBS) * Math.PI * 2).filter((a) => !(cut && isCutAway(a)))
  const middle = (shape.collector + shape.mouth) / 2
  return (
    <Instances key={`${cut}-${length}`} limit={RIBS} frames={1}>
      <boxGeometry args={[0.22, 0.3, Math.hypot(length, ROOF_CENTER - ROOF_EDGE)]} />
      <meshStandardMaterial color="#756C60" roughness={0.6} />
      {angles.map((a) => (
        <Instance key={a} position={[middle * Math.sin(a), (ROOF_CENTER + ROOF_EDGE) / 2, middle * Math.cos(a)]} rotation={new THREE.Euler(slope, a, 0, 'YXZ')} />
      ))}
    </Instances>
  )
}

function Posts({ shape, cut }) {
  const rings = [1, 0.76, 0.52, 0.3].map((share) => shape.mouth + (shape.collector - shape.mouth) * share)
  const places = rings.flatMap((r, ring) => {
    const count = ring === 0 ? RIBS : RIBS / 2
    return Array.from({ length: count }, (_, i) => ({ r, a: (i / count) * Math.PI * 2 }))
  }).filter(({ a }) => !(cut && isCutAway(a)))
  return (
    <Instances key={`${cut}-${shape.collector}-${shape.mouth}`} limit={places.length} frames={1}>
      <cylinderGeometry args={[0.16, 0.16, 1, 8]} />
      <meshStandardMaterial color="#756C60" roughness={0.7} />
      {places.map(({ r, a }) => {
        const height = roofHeight(shape, r)
        return <Instance key={`${r}-${a}`} position={[r * Math.sin(a), height / 2, r * Math.cos(a)]} scale={[1, height, 1]} />
      })}
    </Instances>
  )
}

// rings that hold the panels
function Rings({ shape, cut }) {
  const geometry = useGeometry(() => {
    const points = []
    const [start, length] = sweep(cut)
    const count = Math.round((shape.collector - shape.mouth) / 9)
    const steps = 96
    for (let k = 0; k <= count; k += 1) {
      const r = shape.mouth + ((shape.collector - shape.mouth) * k) / count
      const y = roofHeight(shape, r) + 0.2
      for (let i = 0; i < steps; i += 1) {
        for (const j of [i, i + 1]) {
          const a = start + (length * j) / steps
          points.push(r * Math.sin(a), y, r * Math.cos(a))
        }
      }
    }
    return new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(points, 3))
  }, [shape, cut])
  return (
    <lineSegments geometry={geometry}>
      <lineBasicMaterial color="#756C60" transparent opacity={0.55} />
    </lineSegments>
  )
}

export function Collector({ shape, cover, cut }) {
  const roof = useGeometry(
    () => turned([[shape.collector, ROOF_EDGE], [shape.mouth, ROOF_CENTER]], cut, 96),
    [shape, cut],
  )
  return (
    <group>
      <mesh rotation-x={-Math.PI / 2} position-y={0.2} receiveShadow>
        <circleGeometry args={[shape.collector, 96]} />
        <meshStandardMaterial color="#5B4F43" roughness={1} />
      </mesh>
      <mesh geometry={roof} renderOrder={2}>
        <meshPhysicalMaterial key={cover} transparent depthWrite={false} side={THREE.DoubleSide} {...COVERS[cover]} />
      </mesh>
      <Rings shape={shape} cut={cut} />
      <Ribs shape={shape} cut={cut} />
      <Posts shape={shape} cut={cut} />
    </group>
  )
}
