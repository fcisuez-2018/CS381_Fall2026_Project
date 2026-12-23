import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useRef } from 'react'
import { illustrativeRpm } from './shape.js'

// above this the blades look like they spin backwards
const FASTEST_DRAWN_RPM = 160

// moves smoothly to the latest result
export function Motion({ shape, result, air, rotor, moving, pace }) {
  const invalidate = useThree((state) => state.invalidate)
  useEffect(() => invalidate(), [invalidate, result, shape, moving])

  useFrame((_, elapsed) => {
    const now = air.current
    now.pace = pace
    if (!result) return
    const speed = result.air_velocity_m_s ?? 0
    const flow = result.mass_flow_rate_kg_s ?? 0
    const rise = result.collector_dt_k ?? 0
    const step = moving && now.known ? 1 - Math.exp(-3 * Math.min(elapsed, 0.1)) : 1
    now.known = true
    now.speed += (speed - now.speed) * step
    now.massFlow += (flow - now.massFlow) * step
    now.rise += (rise - now.rise) * step
    if (speed > 0) now.density = flow / (Math.PI * shape.radius ** 2 * speed)
    if (moving && rotor.current) {
      const rpm = Math.min(FASTEST_DRAWN_RPM, illustrativeRpm(now.speed, shape.bladeRadius) * pace)
      rotor.current.rotation.y -= (rpm / 60) * Math.PI * 2 * Math.min(elapsed, 0.1)
    }
  }, -1)
  return null
}

// only redraw shadows when something changed
export function StillShadows({ watch }) {
  const gl = useThree((state) => state.gl)
  const left = useRef(4)
  useEffect(() => {
    gl.shadowMap.autoUpdate = false
    return () => {
      gl.shadowMap.autoUpdate = true
    }
  }, [gl])
  // a few frames, parts load one after another
  useEffect(() => {
    left.current = 4
  }, [watch])
  useFrame(() => {
    if (left.current <= 0) return
    left.current -= 1
    gl.shadowMap.needsUpdate = true
  })
  return null
}
