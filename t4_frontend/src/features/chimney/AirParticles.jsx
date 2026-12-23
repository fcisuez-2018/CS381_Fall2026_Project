import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { evenStart, pathLengths, pointAt, speedAt } from './airflow.js'
import { randomFrom } from './desert.js'
import { airColor } from './shape.js'

const vertexShader = `
  attribute vec4 tint;
  uniform float scale;
  uniform float dots;
  varying vec4 vTint;
  void main() {
    vec4 seen = modelViewMatrix * vec4(position, 1.0);
    vTint = tint;
    gl_PointSize = clamp(0.9 * scale / -seen.z, 2.6 * dots, 9.0 * dots);
    gl_Position = projectionMatrix * seen;
  }`
const fragmentShader = `
  varying vec4 vTint;
  void main() {
    float edge = 1.0 - smoothstep(0.35, 0.5, distance(gl_PointCoord, vec2(0.5)));
    if (edge * vTint.a < 0.02) discard;
    gl_FragColor = vec4(vTint.rgb, edge * vTint.a * 0.9);
  }`

// colors for 0 to 45 K
const SCALE = Array.from({ length: 46 }, (_, kelvin) => airColor(kelvin).match(/\d+/g).map((v) => Number(v) / 255))

// moving air, skips react while it runs
export function AirParticles({ shape, air, moving }) {
  const count = window.matchMedia('(max-width: 640px)').matches ? 500 : 1500
  const lengths = useMemo(() => pathLengths(shape), [shape])
  const dirty = useRef(true)

  const { geometry, angles, levels } = useMemo(() => {
    const made = new THREE.BufferGeometry()
    made.setAttribute('position', new THREE.BufferAttribute(new Float32Array(count * 3), 3))
    made.setAttribute('tint', new THREE.BufferAttribute(new Float32Array(count * 4), 4))
    const random = randomFrom(77)
    const turn = Float32Array.from({ length: count }, () => random() * Math.PI * 2)
    const level = Float32Array.from({ length: count }, random)
    return { geometry: made, angles: turn, levels: level }
  }, [count])
  useEffect(() => () => geometry.dispose(), [geometry])

  // keep the position when the size changes
  const shares = useRef(null)
  const material = useMemo(() => new THREE.ShaderMaterial({
    vertexShader, fragmentShader, transparent: true, depthWrite: false, uniforms: { scale: { value: 1 }, dots: { value: 1 } },
  }), [])
  useEffect(() => () => material.dispose(), [material])
  useEffect(() => {
    dirty.current = true
  }, [shape])

  useFrame((state, elapsed) => {
    const { camera, size, viewport } = state
    material.uniforms.dots.value = viewport.dpr
    material.uniforms.scale.value = (size.height * viewport.dpr) / (2 * Math.tan((camera.fov * Math.PI) / 360))
    const now = air.current
    if (!shares.current || shares.current.length !== count) {
      if (!now.known) return
      shares.current = evenStart(shape, lengths, now, count).map((distance) => distance / lengths.total)
      dirty.current = true
    }
    if (!moving && !dirty.current && now.drawnRise === now.rise) return
    dirty.current = false
    now.drawnRise = now.rise
    const seconds = moving ? Math.min(elapsed, 0.1) * now.pace : 0
    const place = geometry.attributes.position
    const tint = geometry.attributes.tint
    const point = {}
    const strength = 0.3 + 0.7 * Math.min(1, now.speed / 2) // still air fades
    for (let i = 0; i < count; i += 1) {
      let distance = shares.current[i] * lengths.total
      distance += speedAt(shape, lengths, distance, now) * seconds
      if (distance >= lengths.total) distance %= lengths.total
      shares.current[i] = distance / lengths.total
      pointAt(shape, lengths, distance, levels[i], point)
      place.setXYZ(i, point.r * Math.sin(angles[i]), point.y, point.r * Math.cos(angles[i]))
      const [r, g, b] = SCALE[Math.round(Math.min(45, Math.max(0, now.rise * point.heat)))]
      tint.setXYZW(i, r, g, b, point.alpha * strength)
    }
    place.needsUpdate = true
    tint.needsUpdate = true
  })
  return <points geometry={geometry} material={material} frustumCulled={false} renderOrder={3} />
}
