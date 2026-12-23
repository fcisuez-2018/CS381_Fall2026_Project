import { Instance, Instances } from '@react-three/drei'
import * as THREE from 'three'
import { useGeometry } from './geometry.js'
import { airColor, roofHeight } from './shape.js'

// arrow pointing up
function arrow() {
  const profile = [[0, -0.5], [0.028, -0.5], [0.028, 0.2], [0.028, 0.2], [0.095, 0.2], [0.095, 0.2], [0, 0.5]]
  return new THREE.LatheGeometry(profile.map(([r, y]) => new THREE.Vector2(r, y)), 20)
}

// air path when the animation is off
export function AirArrows({ shape, rise }) {
  const geometry = useGeometry(arrow, [])
  const arrows = []
  for (const share of [0.95, 0.7, 0.45, 0.22]) {
    const r = shape.mouth + (shape.collector - shape.mouth) * share
    const size = Math.min(18, shape.collector * 0.13)
    for (let i = 0; i < 16; i += 1) {
      const a = ((i + 0.5) / 16) * Math.PI * 2
      arrows.push({
        position: [r * Math.sin(a), roofHeight(shape, r) * 0.5, r * Math.cos(a)],
        rotation: new THREE.Euler(-Math.PI / 2, a, 0, 'YXZ'), size, heat: 1 - share,
      })
    }
  }
  const tall = shape.radius * 2.6
  const from = shape.turbineY + tall
  const count = Math.max(2, Math.floor((shape.height - from) / (tall * 1.6)) + 1)
  for (let i = 0; i <= count; i += 1) {
    arrows.push({ position: [0, from + ((shape.height + tall * 0.7 - from) * i) / count, 0], rotation: [0, 0, 0], size: tall, heat: 1 })
  }
  return (
    <Instances key={arrows.length} limit={arrows.length} geometry={geometry} frames={2}>
      <meshStandardMaterial roughness={0.9} />
      {arrows.map((item, i) => (
        <Instance key={i} position={item.position} rotation={item.rotation} scale={item.size} color={airColor((rise ?? 0) * item.heat)} />
      ))}
    </Instances>
  )
}
