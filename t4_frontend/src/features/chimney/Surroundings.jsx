// things around the plant

import { Instance, Instances } from '@react-three/drei'
import { useEffect, useMemo } from 'react'
import * as THREE from 'three'
import { fenceAt, FLAT, groundHeight, randomFrom, ridge, ROAD_WIDTH, roadX, scatter } from './desert.js'
import { useGeometry } from './geometry.js'

const FENCE_HEIGHT = 2.6
const GATE = 10
const PALE_SAND = new THREE.Color('#DCC49A')
const DEEP_SAND = new THREE.Color('#BD9562')

// gravel that turns into dunes
function Dunes() {
  const geometry = useGeometry(() => {
    const AROUND = 200
    const radii = [0, FLAT]
    while (radii.at(-1) < 3600) radii.push(radii.at(-1) + Math.max(9, (radii.at(-1) - 250) * 0.055))
    const place = []
    const color = []
    const index = []
    const mix = new THREE.Color()
    radii.forEach((r, ring) => {
      for (let i = 0; i <= AROUND; i += 1) {
        const a = (i / AROUND) * Math.PI * 2
        const x = r * Math.sin(a)
        const z = r * Math.cos(a)
        const y = groundHeight(x, z)
        place.push(x, y, z)
        const patches = 0.5 + 0.5 * Math.sin(x * 0.012 + Math.sin(z * 0.009) * 2)
        mix.copy(DEEP_SAND).lerp(PALE_SAND, Math.min(1, 0.35 + y / 22 + patches * 0.25))
        color.push(mix.r, mix.g, mix.b)
        if (ring < radii.length - 1 && i < AROUND) {
          const here = ring * (AROUND + 1) + i
          index.push(here, here + AROUND + 1, here + 1, here + 1, here + AROUND + 1, here + AROUND + 2)
        }
      }
    })
    const made = new THREE.BufferGeometry()
    made.setAttribute('position', new THREE.Float32BufferAttribute(place, 3))
    made.setAttribute('color', new THREE.Float32BufferAttribute(color, 3))
    made.setIndex(index)
    made.computeVertexNormals()
    return made
  }, [])
  return (
    <mesh geometry={geometry} receiveShadow>
      <meshStandardMaterial vertexColors roughness={1} />
    </mesh>
  )
}

// mountains
function Mountains({ distance, height, seed, color }) {
  const geometry = useGeometry(() => {
    const line = ridge(seed, height)
    const random = randomFrom(seed + 5)
    const place = []
    const index = []
    line.forEach(([a, top], i) => {
      const fold = i === line.length - 1 ? 0 : (random() - 0.5) * 120
      // foot, shoulder, crest
      for (const [out, up] of [[-330, -0.02], [-130 + fold, 0.45], [0, 1]]) {
        place.push((distance + out) * Math.sin(a), top * up - 4, (distance + out) * Math.cos(a))
      }
      if (i) {
        const b = i * 3
        for (const row of [0, 1]) index.push(b - 3 + row, b + row, b - 2 + row, b - 2 + row, b + row, b + 1 + row)
      }
    })
    const flat = new THREE.BufferGeometry()
    flat.setAttribute('position', new THREE.Float32BufferAttribute(place, 3))
    flat.setIndex(index)
    const faceted = flat.toNonIndexed()
    faceted.computeVertexNormals()
    flat.dispose()
    return faceted
  }, [distance, height, seed])
  return (
    <mesh geometry={geometry}>
      <meshStandardMaterial color={color} roughness={1} side={THREE.DoubleSide} />
    </mesh>
  )
}

// only outside the fence
const outside = (places, edge) => places.filter(({ x, z }) => Math.max(Math.abs(x), Math.abs(z)) > edge + 5)

function Rocks({ edge }) {
  const places = useMemo(() => outside([...scatter(90, 90, 760, 11), ...scatter(60, 700, 1500, 12)], edge), [edge])
  return (
    <Instances key={places.length} limit={places.length} frames={1}>
      <dodecahedronGeometry args={[1, 0]} />
      <meshStandardMaterial color="#9A7B5C" roughness={1} flatShading />
      {places.map(({ x, z, size, turn }, i) => {
        const s = 0.6 + size ** 3 * 5
        return <Instance key={i} position={[x, groundHeight(x, z) + s * 0.15, z]} rotation={[turn, turn * 2, 0]} scale={[s * 1.4, s * 0.8, s]} />
      })}
    </Instances>
  )
}

// bushes and trees
function Plants({ edge }) {
  const bushes = useMemo(() => outside([...scatter(150, 90, 720, 21), ...scatter(60, 700, 1200, 22)], edge), [edge])
  const trees = useMemo(() => outside(scatter(18, 240, 900, 33), edge), [edge])
  return (
    <>
      <Instances key={`b${bushes.length + trees.length}`} limit={bushes.length + trees.length} frames={1}>
        <icosahedronGeometry args={[1, 1]} />
        <meshStandardMaterial color="#7C7A4C" roughness={1} flatShading />
        {bushes.map(({ x, z, size, turn }, i) => (
          <Instance key={i} position={[x, groundHeight(x, z) + 0.3, z]} rotation-y={turn} scale={[0.9 + size * 1.3, 0.6 + size * 0.6, 0.9 + size]} />
        ))}
        {trees.map(({ x, z, size, turn }, i) => (
          <Instance key={`t${i}`} position={[x, groundHeight(x, z) + 4.4 + size * 1.5, z]} rotation-y={turn} scale={[3.6 + size * 2, 0.9 + size * 0.4, 3.2 + size * 1.6]} color="#C2C7A0" />
        ))}
      </Instances>
      <Instances key={`t${trees.length}`} limit={trees.length} frames={1}>
        <cylinderGeometry args={[0.14, 0.26, 1, 6]} />
        <meshStandardMaterial color="#6E5640" roughness={1} />
        {trees.map(({ x, z, size }, i) => <Instance key={i} position={[x, groundHeight(x, z) + 2.1, z]} scale={[1, 4.4 + size * 1.5, 1]} />)}
      </Instances>
    </>
  )
}

// road
function Road({ from, edge }) {
  const geometry = useGeometry(() => {
    const place = []
    const index = []
    let row = 0
    for (let z = from; z < 2300; z += 14, row += 1) {
      const x = roadX(z)
      const y = Math.max(z < edge + 14 ? 0 : -1, groundHeight(x - 4, z), groundHeight(x + 4, z)) + 0.12
      place.push(x - ROAD_WIDTH / 2, y, z, x + ROAD_WIDTH / 2, y, z)
      if (row) index.push(row * 2 - 2, row * 2, row * 2 - 1, row * 2 - 1, row * 2, row * 2 + 1)
    }
    const made = new THREE.BufferGeometry()
    made.setAttribute('position', new THREE.Float32BufferAttribute(place, 3))
    made.setIndex(index)
    made.computeVertexNormals()
    return made
  }, [from, edge])
  return (
    <mesh geometry={geometry} receiveShadow>
      <meshStandardMaterial color="#6F675C" roughness={1} />
    </mesh>
  )
}

// wire pattern
function wireTexture() {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 64
  const pen = canvas.getContext('2d')
  pen.strokeStyle = '#ffffff'
  pen.lineWidth = 6
  pen.beginPath()
  for (const [x1, y1, x2, y2] of [[0, 32, 32, 0], [32, 0, 64, 32], [64, 32, 32, 64], [32, 64, 0, 32]]) {
    pen.moveTo(x1, y1)
    pen.lineTo(x2, y2)
  }
  pen.stroke()
  const texture = new THREE.CanvasTexture(canvas)
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping
  texture.anisotropy = 4
  return texture
}

// fence with an open gate
function Fence({ edge }) {
  const wire = useMemo(wireTexture, [])
  useEffect(() => () => wire.dispose(), [wire])
  const gate = roadX(edge)
  const { posts, geometry } = useMemo(() => {
    const e = edge
    const sides = [
      [[-e, e], [gate - GATE / 2, e]], [[gate + GATE / 2, e], [e, e]], [[e, e], [e, -e]], [[e, -e], [-e, -e]], [[-e, -e], [-e, e]],
    ]
    const found = []
    const place = []
    const uv = []
    const index = []
    sides.forEach(([[x1, z1], [x2, z2]], k) => {
      const length = Math.hypot(x2 - x1, z2 - z1)
      const steps = Math.max(1, Math.round(length / 5))
      for (let i = 0; i <= steps; i += 1) found.push([x1 + ((x2 - x1) * i) / steps, z1 + ((z2 - z1) * i) / steps])
      place.push(x1, 0, z1, x2, 0, z2, x2, FENCE_HEIGHT, z2, x1, FENCE_HEIGHT, z1)
      uv.push(0, 0, length * 2, 0, length * 2, FENCE_HEIGHT * 2, 0, FENCE_HEIGHT * 2)
      index.push(k * 4, k * 4 + 1, k * 4 + 2, k * 4, k * 4 + 2, k * 4 + 3)
    })
    const made = new THREE.BufferGeometry()
    made.setAttribute('position', new THREE.Float32BufferAttribute(place, 3))
    made.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2))
    made.setIndex(index)
    made.computeVertexNormals()
    return { posts: found, geometry: made }
  }, [edge, gate])
  useEffect(() => () => geometry.dispose(), [geometry])
  const rails = [[0, -edge, edge * 2, 0], [edge, 0, edge * 2, 1], [-edge, 0, edge * 2, 1],
    [(-edge + gate - GATE / 2) / 2, edge, gate - GATE / 2 + edge, 0], [(edge + gate + GATE / 2) / 2, edge, edge - gate - GATE / 2, 0]]
  const steel = <meshStandardMaterial color="#6B655C" roughness={0.6} metalness={0.3} />
  return (
    <group>
      <mesh geometry={geometry} renderOrder={1}>
        <meshStandardMaterial color="#8C867B" map={wire} transparent opacity={0.7} depthWrite={false} side={THREE.DoubleSide} roughness={0.8} />
      </mesh>
      <Instances key={`posts-${posts.length}-${edge}`} limit={posts.length} frames={1}>
        <cylinderGeometry args={[0.09, 0.09, FENCE_HEIGHT + 0.3, 6]} />
        {steel}
        {posts.map(([x, z], i) => <Instance key={i} position={[x, (FENCE_HEIGHT + 0.3) / 2, z]} />)}
      </Instances>
      {rails.map(([x, z, length, turned], i) => (
        <mesh key={i} position={[x, FENCE_HEIGHT, z]} rotation-y={turned ? Math.PI / 2 : 0}>
          <boxGeometry args={[length, 0.12, 0.12]} />
          {steel}
        </mesh>
      ))}
      {/* open gate */}
      {[-1, 1].map((side) => (
        <group key={side} position={[gate + (side * GATE) / 2, 0, edge]} rotation-y={side * 1.9 - (side < 0 ? 0 : Math.PI)}>
          {[0.3, FENCE_HEIGHT / 2, FENCE_HEIGHT - 0.1].map((y) => (
            <mesh key={y} position={[GATE / 4, y, 0]}><boxGeometry args={[GATE / 2, 0.12, 0.12]} />{steel}</mesh>
          ))}
          <mesh position={[GATE / 2, FENCE_HEIGHT / 2, 0]}><boxGeometry args={[0.12, FENCE_HEIGHT, 0.12]} />{steel}</mesh>
        </group>
      ))}
    </group>
  )
}

const box = (size, position, color, extra = {}) => ({ size, position, color, ...extra })

// control room and transformer
function ControlRoom({ position }) {
  const parts = [
    box([15, 4.2, 9], [0, 2.1, 0], '#E4D8C0'), box([16, 0.35, 10], [0, 4.35, 0], '#BDA988'),
    box([1.4, 2.4, 0.1], [2.5, 1.2, 4.55], '#6B4A32'),
    ...[-5, -2, 5.6].map((x) => box([1.8, 1.2, 0.1], [x, 2.3, 4.55], '#4C5960')),
    box([1.8, 0.9, 1.2], [-4, 5, -1], '#B8B4AA'),
    // transformer
    box([8, 0.3, 6], [15, 0.15, 0], '#A9A294'), box([3, 2.4, 2.2], [15, 1.5, 0], '#7E8A83'),
    box([0.5, 1.9, 2.6], [13, 1.4, 0], '#68736D'), box([0.5, 1.9, 2.6], [17, 1.4, 0], '#68736D'),
    // pickup
    box([4.6, 0.8, 1.9], [-1, 0.95, 9.5], '#D9D4C8'), box([1.9, 0.8, 1.7], [-0.6, 1.7, 9.5], '#59646A'),
  ]
  return (
    <group position={position}>
      {parts.map(({ size, position: at, color }, i) => (
        <mesh key={i} position={at} castShadow receiveShadow>
          <boxGeometry args={size} />
          <meshStandardMaterial color={color} roughness={0.85} />
        </mesh>
      ))}
      {[[-2.6, 8.6], [-2.6, 10.4], [0.7, 8.6], [0.7, 10.4]].map(([x, z]) => (
        <mesh key={`${x}${z}`} position={[x, 0.42, z]} rotation-x={Math.PI / 2}>
          <cylinderGeometry args={[0.42, 0.42, 0.25, 14]} />
          <meshStandardMaterial color="#332E28" roughness={0.9} />
        </mesh>
      ))}
      {[14, 15, 16].map((x) => (
        <mesh key={x} position={[x, 3.1, 0]}><cylinderGeometry args={[0.12, 0.18, 0.9, 8]} /><meshStandardMaterial color="#8E5B3E" /></mesh>
      ))}
    </group>
  )
}

// everything around the plant
export function Surroundings({ collector }) {
  const edge = fenceAt(collector)
  const inside = edge * 2 - 1
  return (
    <group>
      <Dunes />
      <mesh rotation-x={-Math.PI / 2} receiveShadow>
        <planeGeometry args={[inside, inside]} />
        <meshStandardMaterial color="#D3BE98" roughness={1} />
      </mesh>
      <Mountains distance={2700} height={150} seed={4} color="#A57C60" />
      <Mountains distance={3300} height={330} seed={9} color="#957364" />
      <Rocks edge={edge} />
      <Plants edge={edge} />
      <Road from={edge - 24} edge={edge} />
      <Fence edge={edge} />
      <ControlRoom position={[-edge + 15, 0, edge - 17]} />
    </group>
  )
}
