// draws the cells

import L from 'leaflet'
import { classFor, CLASS_COLORS, darker, NO_VALUE_COLOR } from '../../lib/colorScale.js'

const INK = '#332E28'
const BORDER_ZOOM = 10
const DARK = Object.fromEntries([...CLASS_COLORS, NO_VALUE_COLOR].map((hex) => [hex, darker(hex)]))

// diagonal line pattern
function hatchPattern(context) {
  const size = 7
  const tile = document.createElement('canvas')
  tile.width = tile.height = size * 2
  const pen = tile.getContext('2d')
  pen.strokeStyle = 'rgb(51 46 40 / 0.5)'
  pen.lineWidth = 1.5
  pen.beginPath()
  for (const shift of [-size * 2, 0, size * 2]) {
    pen.moveTo(shift, size * 2)
    pen.lineTo(shift + size * 2, 0)
  }
  pen.stroke()
  const pattern = context.createPattern(tile, 'repeat')
  pattern.setTransform(new DOMMatrix().scale(0.5))
  return pattern
}

// leaflet has no pattern fill so we draw it
const Cell = L.Rectangle.extend({
  _updatePath() {
    L.Rectangle.prototype._updatePath.call(this)
    const renderer = this._renderer
    if (!this.options.hatched || !renderer._drawing || !this._parts.length) return
    const context = renderer._ctx
    renderer._hatch ??= hatchPattern(context)
    context.save()
    context.fillStyle = renderer._hatch
    context.beginPath()
    for (const ring of this._parts) {
      ring.forEach((point, i) => (i ? context.lineTo(point.x, point.y) : context.moveTo(point.x, point.y)))
      context.closePath()
    }
    context.fill()
    context.restore()
  },
})

// all cells on one canvas
export class CellLayer {
  constructor(map, { onHover, onSelect }) {
    this.map = map
    this.renderer = L.canvas({ padding: 0.3 })
    this.group = L.layerGroup().addTo(map)
    this.shapes = new Map()
    this.handlers = { onHover, onSelect }
    this.hovered = null
    this.selected = null
    this.showsBorders = map.getZoom() >= BORDER_ZOOM
    this.onZoom = () => {
      const borders = map.getZoom() >= BORDER_ZOOM
      if (borders === this.showsBorders) return
      this.showsBorders = borders
      for (const id of this.shapes.keys()) this.restyle(id)
    }
    map.on('zoomend', this.onZoom)
  }

  update({ cells, size, breaks, onlySuitable }) {
    this.breaks = breaks
    const known = cells.length === this.shapes.size && cells.every((cell) => this.shapes.has(cell.cell_id))
    if (!known) this.build(cells, size)
    for (const cell of cells) {
      const entry = this.shapes.get(cell.cell_id)
      entry.cell = cell
      entry.hidden = onlySuitable && cell.status !== 'eligible'
      this.restyle(cell.cell_id)
    }
  }

  build(cells, size) {
    this.group.clearLayers()
    this.shapes.clear()
    const half = size / 2
    for (const cell of cells) {
      const { cell_id: id, latitude, longitude } = cell
      const shape = new Cell(
        [[latitude - half, longitude - half], [latitude + half, longitude + half]],
        { renderer: this.renderer, bubblingMouseEvents: false },
      )
      shape.on('mouseover', () => !this.shapes.get(id).hidden && this.hover(id))
      shape.on('mouseout', () => this.hover(null))
      shape.on('click', () => !this.shapes.get(id).hidden && this.handlers.onSelect(id))
      this.shapes.set(id, { shape, cell, hidden: false })
      this.group.addLayer(shape)
    }
  }

  restyle(id) {
    const entry = this.shapes.get(id)
    if (!entry) return
    const { shape, cell, hidden } = entry
    const found = classFor(cell.value, this.breaks)
    const color = found === null ? NO_VALUE_COLOR : CLASS_COLORS[found - 1]
    const marked = !hidden && (id === this.hovered || id === this.selected)
    shape.options.hatched = !hidden && cell.failed_rules.length > 0
    shape.setStyle({
      fill: !hidden, fillColor: color, fillOpacity: 0.8,
      stroke: marked || (!hidden && this.showsBorders),
      color: marked ? INK : DARK[color], weight: marked ? 2 : 0.7, opacity: 1,
    })
    if (marked) shape.bringToFront()
  }

  hover(id) {
    const previous = this.hovered
    if (previous === id) return
    this.hovered = id
    if (previous) this.restyle(previous)
    if (id) this.restyle(id)
    this.handlers.onHover(id ? this.shapes.get(id).cell : null)
  }

  select(id) {
    const previous = this.selected
    this.selected = id
    if (previous) this.restyle(previous)
    if (id) this.restyle(id)
  }

  // cell at a point, for the keyboard
  at(latlng) {
    for (const { cell, shape, hidden } of this.shapes.values()) {
      if (!hidden && shape.getBounds().contains(latlng)) return cell
    }
    return null
  }

  remove() {
    this.map.off('zoomend', this.onZoom)
    this.group.remove()
    this.renderer.remove()
  }
}
