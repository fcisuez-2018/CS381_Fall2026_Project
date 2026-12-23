// helpers for building 3d shapes

import { useEffect, useMemo } from 'react'
import * as THREE from 'three'
import { wallProfile } from './shape.js'

// rebuild only when deps change, free the old one
export function useGeometry(build, deps) {
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const geometry = useMemo(build, deps)
  useEffect(() => () => geometry.dispose(), [geometry])
  return geometry
}

// the cutaway leaves out the front quarter
export const sweep = (cut) => (cut ? [Math.PI / 2, Math.PI * 1.5] : [0, Math.PI * 2])
export const isCutAway = (angle) => angle > 0.001 && angle < Math.PI / 2 - 0.001

// turns points around the axis
export function turned(points, cut, segments = 72) {
  const [start, length] = sweep(cut)
  const geometry = new THREE.LatheGeometry(points.map(([r, y]) => new THREE.Vector2(r, y)), segments, start, length)
  const { uv, position } = geometry.attributes
  for (let i = 0; i < uv.count; i += 1) uv.setXY(i, uv.getX(i) * (length / (Math.PI * 2)), position.getY(i))
  return geometry
}

// the two cut faces of the wall
export function cutFaces(shape, inner, outer) {
  const outline = [...wallProfile(shape, inner), ...wallProfile(shape, outer).reverse()]
  const flat = new THREE.ShapeGeometry(new THREE.Shape(outline.map(([r, y]) => new THREE.Vector2(r, y))))
  const count = flat.attributes.position.count
  const position = new Float32Array(count * 6)
  const normal = new Float32Array(count * 6)
  for (let i = 0; i < count; i += 1) {
    const r = flat.attributes.position.getX(i)
    const y = flat.attributes.position.getY(i)
    position.set([r, y, 0], i * 3)
    position.set([0, y, r], (count + i) * 3)
    normal.set([0, 0, 1], i * 3)
    normal.set([1, 0, 0], (count + i) * 3)
  }
  const index = [...flat.index.array]
  // second face is mirrored, so flip its triangles
  const mirrored = []
  for (let i = 0; i < index.length; i += 3) mirrored.push(index[i] + count, index[i + 2] + count, index[i + 1] + count)
  flat.dispose()
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(position, 3))
  geometry.setAttribute('normal', new THREE.BufferAttribute(normal, 3))
  geometry.setIndex([...index, ...mirrored])
  return geometry
}

// one twisted blade
export function blade(hubRadius, tipRadius) {
  const SECTIONS = 18
  const AROUND = 20
  const position = []
  const index = []
  for (let i = 0; i <= SECTIONS; i += 1) {
    const s = i / SECTIONS
    const r = hubRadius + (tipRadius - hubRadius) * s
    const chord = tipRadius * (0.36 - 0.22 * s) * (s > 0.92 ? Math.sqrt(Math.max(0.08, 1 - ((s - 0.92) / 0.08) ** 2)) : 1)
    const twist = (50 - 38 * s ** 0.7) * (Math.PI / 180)
    const thickness = 0.2 - 0.09 * s
    for (let j = 0; j < AROUND; j += 1) {
      const angle = (j / AROUND) * Math.PI * 2
      const x = (1 + Math.cos(angle)) / 2
      const half = 5 * thickness * (0.2969 * Math.sqrt(x) - 0.126 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1036 * x ** 4)
      const along = (x - 0.35) * chord
      const across = (0.16 * x * (1 - x) + Math.sign(Math.sin(angle)) * half) * chord
      position.push(r, along * Math.sin(twist) + across * Math.cos(twist), along * Math.cos(twist) - across * Math.sin(twist))
      if (i < SECTIONS) {
        const a = i * AROUND + j
        const b = i * AROUND + ((j + 1) % AROUND)
        index.push(a, a + AROUND, b, b, a + AROUND, b + AROUND)
      }
    }
  }
  const tip = SECTIONS * AROUND
  for (let j = 1; j < AROUND - 1; j += 1) index.push(tip, tip + j, tip + j + 1)
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(position, 3))
  geometry.setIndex(index)
  geometry.computeVertexNormals()
  return geometry
}

// small repeated pattern for the wall
function pattern(draw, [turns, meters]) {
  const canvas = document.createElement('canvas')
  canvas.width = 256
  canvas.height = 256
  draw(canvas.getContext('2d'))
  const texture = new THREE.CanvasTexture(canvas)
  texture.wrapS = THREE.RepeatWrapping
  texture.wrapT = THREE.RepeatWrapping
  texture.repeat.set(1 / turns, 1 / meters)
  texture.anisotropy = 8
  texture.colorSpace = THREE.SRGBColorSpace
  return texture
}

export const steelPanels = () =>
  pattern((pen) => {
    pen.fillStyle = '#ffffff'
    pen.fillRect(0, 0, 256, 256)
    pen.fillStyle = '#6f777b'
    pen.fillRect(0, 0, 9, 256)
    pen.fillStyle = '#c3c9cb'
    pen.fillRect(9, 0, 8, 256)
    pen.fillStyle = '#a7aeb1'
    pen.fillRect(0, 0, 256, 3)
  }, [1 / 20, 12])

export const concreteRings = () =>
  pattern((pen) => {
    pen.fillStyle = '#ffffff'
    pen.fillRect(0, 0, 256, 256)
    // light patches
    let seed = 7
    const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647
    for (let i = 0; i < 260; i += 1) {
      pen.fillStyle = `rgba(90, 84, 74, ${0.015 + random() * 0.03})`
      pen.fillRect(random() * 256, random() * 256, 10 + random() * 60, 3 + random() * 14)
    }
    pen.fillStyle = 'rgba(90, 84, 74, 0.5)'
    pen.fillRect(0, 0, 256, 7)
  }, [1 / 5, 5])
