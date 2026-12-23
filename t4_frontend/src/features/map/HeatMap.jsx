// the leaflet map

import L from 'leaflet'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Circle, CircleMarker, GeoJSON, MapContainer, Polyline, TileLayer, Tooltip, useMap } from 'react-leaflet'
import { coordinates, metricValue, STATUS } from '../../lib/format.js'
import { CellLayer } from './cellLayer.js'

const LIMITS = [[26.4, 30.4], [32.6, 36.4]]
const OUTLINE = { color: '#332E28', weight: 1.5, fill: false, interactive: false }
const OSM = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'

const describe = (cell, metric) =>
  `${metricValue(cell.value, metric)}\n${coordinates(cell.latitude, cell.longitude)}\n${STATUS[cell.status]}`

function Cells({ data, breaks, onlySuitable, selected, onSelect }) {
  const map = useMap()
  const layer = useRef(null)
  const latest = useRef({ metric: data.metric, onSelect })
  latest.current = { metric: data.metric, onSelect }
  const [aiming, setAiming] = useState(false)

  useEffect(() => {
    const tip = L.tooltip({ direction: 'top', offset: [0, -6], opacity: 1 })
    const show = (cell) => {
      if (!cell) return tip.remove()
      return tip.setLatLng([cell.latitude, cell.longitude]).setContent(describe(cell, latest.current.metric)).addTo(map)
    }
    const cells = new CellLayer(map, { onHover: show, onSelect: (id) => latest.current.onSelect(id) })
    layer.current = cells

    // keyboard: arrows move, enter opens the cell
    const box = map.getContainer()
    let keyboard = false
    const aim = () => keyboard && cells.hover(cells.at(map.getCenter())?.cell_id ?? null)
    const onFocus = () => {
      keyboard = box.matches(':focus-visible')
      setAiming(keyboard)
      aim()
    }
    const onBlur = () => {
      if (keyboard) cells.hover(null)
      keyboard = false
      setAiming(false)
    }
    const onKey = (event) => {
      if (event.key !== 'Enter' || event.target !== box) return
      const cell = cells.at(map.getCenter())
      if (cell) latest.current.onSelect(cell.cell_id)
    }
    box.addEventListener('focus', onFocus)
    box.addEventListener('blur', onBlur)
    box.addEventListener('keydown', onKey)
    map.on('moveend', aim)
    return () => {
      box.removeEventListener('focus', onFocus)
      box.removeEventListener('blur', onBlur)
      box.removeEventListener('keydown', onKey)
      map.off('moveend', aim)
      tip.remove()
      cells.remove()
      layer.current = null
    }
  }, [map])

  useEffect(() => {
    layer.current.update({ cells: data.cells, size: data.cell_size_deg, breaks, onlySuitable })
  }, [data, breaks, onlySuitable])

  useEffect(() => layer.current.select(selected), [selected, data])

  if (!aiming) return null
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 z-[450] grid place-items-center text-section">
      +
    </div>
  )
}

// zoom to the region
function Fit({ bounds }) {
  const map = useMap()
  useEffect(() => {
    const area = [[bounds.min_lat, bounds.min_lon], [bounds.max_lat, bounds.max_lon]]
    map.fitBounds(area, { animate: false, padding: [12, 12] })
  }, [map, bounds])
  useEffect(() => {
    const watcher = new ResizeObserver(() => map.invalidateSize({ animate: false }))
    watcher.observe(map.getContainer())
    return () => watcher.disconnect()
  }, [map])
  return null
}

function ExtraLayers({ shown, layers, sites }) {
  return (
    <>
      {shown.reserves &&
        layers?.reserves.map((r) => (
          <Circle key={r.name} center={[r.lat, r.lon]} radius={r.radius_km * 1000} pathOptions={{ color: '#4F6B3C', weight: 1.5, dashArray: '5 4', fillOpacity: 0.08 }}>
            <Tooltip sticky>{`${r.name}\nApproximate reserve`}</Tooltip>
          </Circle>
        ))}
      {shown.lines &&
        layers?.grid_lines.map((line) => (
          <Polyline key={line.id} positions={line.points.map((p) => [p.lat, p.lon])} pathOptions={{ color: '#523724', weight: 3, dashArray: '10 5' }}>
            <Tooltip sticky>{`${line.name}\nApproximate high-voltage line`}</Tooltip>
          </Polyline>
        ))}
      {shown.sites &&
        sites?.map((site) => (
          <CircleMarker key={site.site_id} center={[site.latitude, site.longitude]} radius={6} pathOptions={{ color: '#332E28', weight: 2, fillColor: '#FBFAF6', fillOpacity: 1 }}>
            <Tooltip>{`${site.site_id}\nNASA weather site`}</Tooltip>
          </CircleMarker>
        ))}
    </>
  )
}

export function HeatMap({ region, data, breaks, onlySuitable, selected, onSelect, shown, layers, sites, label, attribution }) {
  // needs its own layer or the cells take the mouse events
  const start = useMemo(() => [(region.bounds.min_lat + region.bounds.max_lat) / 2, (region.bounds.min_lon + region.bounds.max_lon) / 2], []) // eslint-disable-line
  return (
    <MapContainer center={start} zoom={7} minZoom={6} maxZoom={13} maxBounds={LIMITS} maxBoundsViscosity={1} preferCanvas={false} className="absolute inset-0 z-0">
      <Name label={label} />
      <TileLayer url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" attribution={`${OSM}. ${attribution}`} />
      <Cells data={data} breaks={breaks} onlySuitable={onlySuitable} selected={selected} onSelect={onSelect} />
      <GeoJSON key={region.id} data={region.outline} style={OUTLINE} interactive={false} />
      <ExtraLayers shown={shown} layers={layers} sites={sites} />
      <Fit bounds={region.bounds} />
    </MapContainer>
  )
}

function Name({ label }) {
  const map = useMap()
  useEffect(() => {
    map.getContainer().setAttribute('role', 'application')
    map.getContainer().setAttribute('aria-label', label)
  }, [map, label])
  return null
}
