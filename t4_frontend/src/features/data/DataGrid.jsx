import {
  columnResizingFeature, columnSizingFeature, columnVisibilityFeature, rowSortingFeature, tableFeatures, useTable,
} from '@tanstack/react-table'
import { useVirtualizer } from '@tanstack/react-virtual'
import { useEffect, useMemo, useRef } from 'react'
import { REGION_NAMES } from '../../components/options.js'
import { number, RULES, STATUS } from '../../lib/format.js'

const ROW_HEIGHT = 34
const features = tableFeatures({ rowSortingFeature, columnVisibilityFeature, columnSizingFeature, columnResizingFeature })
const WIDTHS = { cell_id: 170, region: 125, time: 170, failed_rules: 330, source: 210, land_cover: 125, status: 135, irradiance: 135, air_temp_c: 135, delta_t_k: 140, power_kw: 130 }

function show(column, value) {
  if (value === null || value === undefined) return '–'
  if (column.id === 'region') return REGION_NAMES[value]
  if (column.id === 'status') return STATUS[value]
  if (column.id === 'failed_rules') return value.length ? value.map((rule) => RULES[rule]).join('; ') : '–'
  return column.type === 'number' ? number(value, column.digits ?? 1) : value
}

const SMALL = 'h-7 w-full min-w-0 rounded-sm border border-line bg-panel px-1 text-small font-normal'

function Filter({ column, value, onChange }) {
  if (column.categories) {
    return (
      <select aria-label={`Filter ${column.label}`} className={SMALL} value={value?.values?.[0] ?? ''}
        onChange={(event) => onChange(event.target.value ? { values: [event.target.value] } : null)}>
        <option value="">All</option>
        {column.categories.map((name) => (
          <option key={name} value={name}>{show(column, name)}</option>
        ))}
      </select>
    )
  }
  if (column.type !== 'number') return null
  const change = (key) => (event) => {
    const next = { ...value, [key]: event.target.value === '' ? undefined : Number(event.target.value) }
    onChange(next.min === undefined && next.max === undefined ? null : next)
  }
  return (
    <span className="flex gap-1">
      <input type="number" step="any" placeholder="min" aria-label={`Lowest ${column.label}`} className={SMALL} defaultValue={value?.min} onChange={change('min')} />
      <input type="number" step="any" placeholder="max" aria-label={`Highest ${column.label}`} className={SMALL} defaultValue={value?.max} onChange={change('max')} />
    </span>
  )
}

// sorting and filtering run on the server, only visible rows are drawn
export function DataGrid({ columns, rows, total, visibility, sorting, onSorting, filters, onFilter, showFilters, onNeedMore, selected, onSelect }) {
  const box = useRef(null)
  const definitions = useMemo(
    () => columns.map((column) => ({
      id: column.id, accessorFn: (row) => row[column.id], header: column.label, size: WIDTHS[column.id] ?? 110, minSize: 70, meta: column,
    })),
    [columns],
  )
  const table = useTable({
    features, columns: definitions, data: rows, getRowId: (row) => row.cell_id, manualSorting: true,
    enableSortingRemoval: true, columnResizeMode: 'onChange',
    state: { sorting, columnVisibility: visibility }, onSortingChange: onSorting,
  })
  const headers = table.getHeaderGroups()[0].headers
  const widths = headers.map((header) => header.getSize())
  const totalWidth = widths.reduce((a, b) => a + b, 0)
  const template = widths.map((width) => `${width}px`).join(' ')

  const virtual = useVirtualizer({ count: rows.length, getScrollElement: () => box.current, estimateSize: () => ROW_HEIGHT, overscan: 12 })
  const items = virtual.getVirtualItems()
  const lastShown = items.at(-1)?.index ?? 0
  useEffect(() => {
    if (rows.length < total && lastShown >= rows.length - 40) onNeedMore()
  }, [lastShown, rows.length, total, onNeedMore])

  const groups = []
  headers.forEach((header, index) => {
    const { group } = header.column.columnDef.meta
    if (groups.at(-1)?.name === group) groups.at(-1).span += 1
    else groups.push({ name: group, span: 1, start: index })
  })
  const fixed = 'sticky left-0 z-10 border-r'
  const allRows = table.getRowModel().rows

  return (
    <div ref={box} role="grid" aria-label="Data" aria-rowcount={total} aria-colcount={headers.length} tabIndex={0}
      className="h-full overflow-auto rounded-sm border border-line bg-panel text-small">
      <div style={{ width: totalWidth }} className="min-w-full">
        <div role="rowgroup" className="sticky top-0 z-20 bg-panel">
          <div role="row" className="grid border-b border-line" style={{ gridTemplateColumns: template }}>
            {groups.map((group) => (
              <div key={group.name} role="columnheader" style={{ gridColumn: `span ${group.span}` }} className="border-r border-line bg-accent-tint py-1">
                <span className="sticky left-0 inline-block px-2 font-semibold" style={{ left: group.start === 0 ? 0 : widths[0] }}>{group.name}</span>
              </div>
            ))}
          </div>
          <div role="row" className="grid border-b border-ink-soft bg-panel" style={{ gridTemplateColumns: template }}>
            {headers.map((header, index) => {
              const column = header.column.columnDef.meta
              const direction = header.column.getIsSorted()
              const right = column.type === 'number'
              return (
                <div key={header.id} role="columnheader" aria-sort={direction === 'asc' ? 'ascending' : direction === 'desc' ? 'descending' : 'none'}
                  className={`border-line bg-panel ${index === 0 ? fixed : 'relative'}`}>
                  <button type="button" onClick={header.column.getToggleSortingHandler()} title={`Sort by ${column.label.toLowerCase()}`}
                    className={`block w-full px-2 py-1 -outline-offset-2 hover:bg-page ${right ? 'text-right' : 'text-left'}`}>
                    <span className="block truncate font-semibold">
                      {direction === 'asc' && '↑ '}
                      {direction === 'desc' && '↓ '}
                      {column.label}
                    </span>
                    <span className="block min-h-[18px] text-ink-soft">{column.unit}</span>
                  </button>
                  {showFilters && (
                    <div className="h-9 px-1">
                      <Filter column={column} value={filters[column.id]} onChange={(value) => onFilter(column.id, value)} />
                    </div>
                  )}
                  <span aria-hidden="true" onMouseDown={header.getResizeHandler()} onTouchStart={header.getResizeHandler()} onDoubleClick={() => header.column.resetSize()}
                    className="absolute top-0 right-0 h-full w-2 cursor-col-resize touch-none border-r border-line select-none hover:border-accent" />
                </div>
              )
            })}
          </div>
        </div>
        <div role="rowgroup" className="relative" style={{ height: virtual.getTotalSize() }}>
          {items.map((item) => {
            const row = allRows[item.index]
            const active = row.id === selected
            const background = active ? 'bg-accent-tint' : 'bg-panel group-hover:bg-page'
            return (
              <div key={row.id} role="row" aria-rowindex={item.index + 1} aria-selected={active} onClick={() => onSelect(row.id)}
                className={`group absolute top-0 left-0 grid w-full cursor-pointer border-b border-line ${background}`}
                style={{ gridTemplateColumns: template, height: ROW_HEIGHT, transform: `translateY(${item.start}px)` }}>
                {row.getVisibleCells().map((cell, index) => {
                  const column = cell.column.columnDef.meta
                  const text = show(column, cell.getValue())
                  return (
                    <div key={cell.id} role="gridcell" title={column.assumed && text !== '–' ? 'Assumed value' : undefined}
                      className={`truncate border-line px-2 leading-[33px] tabular-nums ${column.type === 'number' ? 'text-right' : 'text-left'} ${index === 0 ? `${fixed} ${background}` : ''}`}>
                      {index === 0 ? (
                        <button type="button" className="max-w-full truncate -outline-offset-2 hover:underline">{text}</button>
                      ) : column.assumed && text !== '–' ? (
                        <span className="underline decoration-dotted underline-offset-4">{text}</span>
                      ) : (
                        text
                      )}
                    </div>
                  )
                })}
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
