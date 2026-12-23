// 3d scene

import { Environment, Lightformer, OrbitControls } from '@react-three/drei'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { useCallback, useEffect, useImperativeHandle, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { AirArrows } from './AirArrows.jsx'
import { AirParticles } from './AirParticles.jsx'
import { Chimney } from './Chimney.jsx'
import { Collector } from './Collector.jsx'
import { fenceAt, groundHeight } from './desert.js'
import { useGeometry } from './geometry.js'
import { Motion, StillShadows } from './Motion.jsx'
import { ROOF_CENTER, plantShape, roofHeight } from './shape.js'
import { Surroundings } from './Surroundings.jsx'
import { Turbine } from './Turbine.jsx'

const HORIZON = [new THREE.Color('#5E6170'), new THREE.Color('#EADFCB')] // no sun, full sun
const ZENITH = [new THREE.Color('#343C52'), new THREE.Color('#8FB4CB')]
const FOV = 35

// keeps the labels on their points
function LabelMover({ labels, layer }) {
  const point = useRef(new THREE.Vector3())
  useFrame(({ camera, size }) => {
    labels.forEach(({ at, side }, index) => {
      const element = layer.current?.children[index]
      if (!element) return
      const { x, y, z } = point.current.set(...at).project(camera)
      const left = ((x + 1) / 2) * size.width
      const inside = z < 1 && Math.abs(x) < 1 && Math.abs(y) < 1
      const room = element.offsetWidth + 4
      const goesLeft = side === 'left' ? left > room : left + room > size.width
      element.style.visibility = inside ? 'visible' : 'hidden'
      element.style.flexDirection = goesLeft ? 'row-reverse' : 'row'
      element.style.transform = `translate(${goesLeft ? left - element.offsetWidth : left}px, ${((1 - y) / 2) * size.height}px) translateY(-50%)`
    })
  })
  return null
}

function LabelLayer({ labels, ref }) {
  return (
    <div ref={ref} aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
      {labels.map(({ name }) => (
        <div key={name} className="invisible absolute top-0 left-0 flex items-center text-small whitespace-nowrap">
          <span className="h-px w-6 bg-ink sm:w-12" />
          <span className="rounded-sm border border-line bg-panel px-1.5">{name}</span>
        </div>
      ))}
    </div>
  )
}

// person, 1.8 m, for scale
function Person({ position }) {
  return (
    <group position={position}>
      <mesh position-y={0.75} castShadow>
        <capsuleGeometry args={[0.2, 1.1, 6, 12]} />
        <meshStandardMaterial color="#6B4A32" roughness={0.9} />
      </mesh>
      <mesh position-y={1.66}>
        <sphereGeometry args={[0.14, 16, 12]} />
        <meshStandardMaterial color="#C89F7C" roughness={0.9} />
      </mesh>
    </group>
  )
}

// camera position for each view
function viewpoint(name, shape, aspect) {
  const { collector, turbineY, radius } = shape
  if (name === 'turbine') {
    const distance = radius * (aspect < 1 ? 11 : 8)
    return { from: [distance * 0.66, turbineY + distance * 0.36, distance * 0.66], to: [0, turbineY - radius * 0.3, 0] }
  }
  if (name === 'roof') {
    const r = Math.max(collector * 0.5, shape.mouth + 18)
    const y = roofHeight(shape, r) * 0.45
    return { from: [r * 0.991, y, r * -0.13], to: [0, ROOF_CENTER * 0.62, 0] }
  }
  return fitWhole(shape, aspect)
}

// fits the whole plant in the picture
function fitWhole({ height, collector }, aspect) {
  const camera = new THREE.PerspectiveCamera(FOV, aspect, 1, 10000)
  const direction = new THREE.Vector3(0.62, 0.3, 0.78).normalize()
  const points = [new THREE.Vector3(0, height * 1.09, 0)]
  for (let i = 0; i < 24; i += 1) {
    const a = (i / 24) * Math.PI * 2
    points.push(new THREE.Vector3(collector * 1.05 * Math.sin(a), 0, collector * 1.05 * Math.cos(a)))
  }
  const to = new THREE.Vector3(0, height * 0.42, 0)
  let distance = Math.max(height, collector) * 3
  for (let step = 0; step < 24; step += 1) {
    camera.position.copy(to).addScaledVector(direction, distance)
    camera.lookAt(to)
    camera.updateMatrixWorld()
    const seen = points.map((p) => p.clone().project(camera))
    const top = Math.max(...seen.map((p) => p.y))
    const bottom = Math.min(...seen.map((p) => p.y))
    const wide = Math.max(...seen.map((p) => Math.abs(p.x)))
    to.y += ((top + bottom) / 2) * distance * Math.tan((FOV * Math.PI) / 360)
    distance *= 1 + (Math.max((top - bottom) / 2, wide) / 0.93 - 1) * 0.7
  }
  return { from: to.clone().addScaledVector(direction, distance).toArray(), to: to.toArray() }
}

function Rig({ shape, ref }) {
  const camera = useThree((state) => state.camera)
  const size = useThree((state) => state.size)
  const invalidate = useThree((state) => state.invalidate)
  const controls = useRef(null)
  const moved = useRef(false)
  const framed = useRef(null)
  const latest = useRef(shape)
  latest.current = shape
  const aspect = size.width / size.height

  const show = useCallback((name) => {
    const { from, to } = viewpoint(name, latest.current, aspect)
    camera.position.set(...from)
    controls.current.target.set(...to)
    controls.current.update()
    framed.current = { name, height: latest.current.height, collector: latest.current.collector, aspect }
    moved.current = false
    invalidate()
  }, [aspect, camera, invalidate])
  useImperativeHandle(ref, () => ({ show }), [show])

  // fit again after a big size change, unless the user moved the camera
  useEffect(() => {
    const last = framed.current
    const far = (a, b) => Math.abs(a / b - 1) > 0.15
    if (!last) show('whole')
    else if (!moved.current && (far(shape.height, last.height) || far(shape.collector, last.collector) || far(aspect, last.aspect))) show(last.name)
  }, [shape, aspect, show])

  // keep the camera target inside the plant
  const limit = () => {
    const { target } = controls.current
    target.y = Math.min(shape.height, Math.max(1, target.y))
    const away = Math.hypot(target.x, target.z)
    if (away > shape.collector) {
      target.x *= shape.collector / away
      target.z *= shape.collector / away
    }
    camera.position.y = Math.max(camera.position.y, groundHeight(camera.position.x, camera.position.z) + 1.5)
  }
  return (
    <OrbitControls
      ref={controls} makeDefault enableDamping={false} minDistance={6} maxDistance={1600} maxPolarAngle={Math.PI / 2 + 0.25}
      onStart={() => (moved.current = true)} onChange={limit}
    />
  )
}

// sky, follows the camera
function Sky({ day }) {
  const dome = useRef(null)
  const horizon = useMemo(() => HORIZON[0].clone().lerp(HORIZON[1], day), [day])
  const geometry = useGeometry(() => {
    const made = new THREE.SphereGeometry(5000, 32, 32)
    const top = ZENITH[0].clone().lerp(ZENITH[1], day)
    const color = new THREE.Color()
    const { position } = made.attributes
    const colors = []
    for (let i = 0; i < position.count; i += 1) {
      const up = Math.max(0, position.getY(i) / 5000)
      color.copy(horizon).lerp(top, Math.min(1, up * 1.7) ** 0.7)
      colors.push(color.r, color.g, color.b)
    }
    made.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3))
    return made
  }, [day, horizon])
  useFrame(({ camera }) => dome.current.position.copy(camera.position))
  return (
    <>
      <fog attach="fog" args={[horizon, 700, 5000]} />
      <mesh ref={dome} geometry={geometry} renderOrder={-1} frustumCulled={false}>
        <meshBasicMaterial vertexColors side={THREE.BackSide} fog={false} depthWrite={false} toneMapped={false} />
      </mesh>
    </>
  )
}

function Light({ day, reach }) {
  return (
    <>
      <hemisphereLight args={['#FFFFFF', '#CDB994', 0.15 + 0.45 * day]} />
      <directionalLight
        color="#FFF9EF" intensity={2.1 * day} position={[reach * 0.9, reach * 1.5, reach * 0.25]} castShadow
        shadow-mapSize={[2048, 2048]} shadow-bias={-0.0006} shadow-normalBias={0.4} key={Math.round(reach / 40)}
      >
        <orthographicCamera attach="shadow-camera" args={[-reach, reach, reach, -reach, 1, reach * 4]} />
      </directionalLight>
      <Environment resolution={128} frames={1} environmentIntensity={0.25 + 0.4 * day}>
        <color attach="background" args={['#CFC8BA']} />
        <Lightformer intensity={2.2} position={[0, 10, 0]} rotation-x={Math.PI / 2} scale={[20, 20, 1]} color="#FFFFFF" />
        <Lightformer intensity={1.6} position={[10, 4, 6]} scale={[4, 14, 1]} color="#FFF3DC" target={[0, 0, 0]} />
        <Lightformer intensity={0.9} position={[-10, 3, 2]} scale={[3, 14, 1]} color="#E8EEF0" target={[0, 0, 0]} />
      </Environment>
    </>
  )
}

// the 3d plant
export default function Scene({ design, result, options, ref }) {
  const { height, radius, collector, material, cover, irradiance } = design
  const shape = useMemo(() => plantShape({ height, radius, collector }), [height, radius, collector])
  const edge = collector + 5
  const day = Math.min(1, irradiance / 1000)
  const blowing = options.air && irradiance > 0
  const { moving, pace } = options
  const air = useRef({ speed: 0, massFlow: 0, density: 1.1, rise: 0, drawnRise: null, pace: 1, known: false })
  const rotor = useRef(null)
  const reach = Math.max(fenceAt(collector) * 1.3, height * 0.75)
  const layer = useRef(null)
  const labelAt = shape.mouth + (collector - shape.mouth) * 0.35
  const labels = [
    { name: 'Chimney', at: [radius, height * 0.82, 0], side: 'right' },
    { name: 'Collector roof', at: [-labelAt, roofHeight(shape, labelAt), 0], side: 'left' },
    { name: 'Turbine', at: [shape.bladeRadius * 0.6, shape.turbineY, -shape.bladeRadius * 0.1], side: 'right' },
    { name: 'Person, 1.8 m', at: [edge * 0.6, 1.8, edge * 0.8], side: 'right' },
    ...(blowing ? [{ name: 'Warm air', at: [0, height * 0.55, radius * 0.4], side: 'left' }] : []),
  ]
  return (
    <>
      <Canvas
        frameloop={moving ? 'always' : 'demand'} dpr={[1, 2]} shadows="percentage" camera={{ fov: FOV, near: 1, far: 8000, position: [260, 160, 320] }}
        gl={{ antialias: true, toneMapping: THREE.NeutralToneMapping, toneMappingExposure: 0.95 }} role="img"
        aria-label={`Model of the plant: chimney ${Math.round(height)} m high, collector ${Math.round(collector)} m in radius`}
      >
        <Sky day={day} />
        <Light day={day} reach={reach} />
        <StillShadows watch={`${height} ${radius} ${collector} ${material} ${options.cutaway} ${day}`} />
        <Motion shape={shape} result={result} air={air} rotor={rotor} moving={moving} pace={pace} />
        <Surroundings collector={collector} />
        <Collector shape={shape} cover={cover} cut={options.cutaway} />
        <Chimney shape={shape} material={material} cut={options.cutaway} />
        <Turbine shape={shape} rotor={rotor} />
        <Person position={[edge * 0.6, 0, edge * 0.8]} />
        {options.air && <AirParticles shape={shape} air={air} moving={moving} />}
        {blowing && !moving && <AirArrows shape={shape} rise={result?.collector_dt_k} />}
        {options.labels && <LabelMover labels={labels} layer={layer} />}
        <Rig shape={shape} ref={ref} />
      </Canvas>
      {options.labels && <LabelLayer ref={layer} labels={labels} />}
    </>
  )
}
