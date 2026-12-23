// shared inputs

import { useId, useState } from 'react'

const BOX = 'h-9 rounded-sm border border-line bg-panel px-2 text-body hover:border-ink-soft disabled:text-ink-soft disabled:bg-page'

const BUTTONS = {
  primary: 'border-accent bg-accent text-white hover:bg-accent-dark hover:border-accent-dark',
  plain: 'border-line bg-panel text-ink hover:border-ink-soft',
  danger: 'border-danger bg-danger text-white hover:opacity-90',
}

export function Button({ kind = 'plain', className = '', ...props }) {
  return (
    <button
      type="button"
      className={`h-9 shrink-0 rounded-sm border px-3 text-body disabled:border-line disabled:bg-page disabled:text-ink-soft ${BUTTONS[kind]} ${className}`}
      {...props}
    />
  )
}

// row of controls
export function ControlRow({ children, label }) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap items-end gap-x-4 gap-y-3">
      {children}
    </div>
  )
}

// options is a list of [value, label]
export function Select({ label, value, onChange, options, className = '', hint, disabled }) {
  const id = useId()
  return (
    <div className={`flex min-w-0 flex-col gap-1 ${className}`}>
      <label htmlFor={id} className="text-small text-ink-soft">
        {label}
      </label>
      <select id={id} value={value ?? ''} disabled={disabled} onChange={(event) => onChange(event.target.value)} className={`${BOX} max-w-full`}
        aria-describedby={hint ? `${id}-hint` : undefined}>
        {options.map(([key, name]) => (
          <option key={key} value={key}>
            {name}
          </option>
        ))}
      </select>
      {hint && <p id={`${id}-hint`} className="text-small text-ink-soft">{hint}</p>}
    </div>
  )
}

export function TextField({ label, value, onChange, className = '', ...props }) {
  const id = useId()
  return (
    <div className={`flex min-w-0 flex-col gap-1 ${className}`}>
      <label htmlFor={id} className="text-small text-ink-soft">
        {label}
      </label>
      <input id={id} value={value} onChange={(event) => onChange(event.target.value)} className={`${BOX} w-full`} {...props} />
    </div>
  )
}

export function Checkbox({ label, checked, onChange, disabled, className = '' }) {
  return (
    <label className={`flex min-h-9 items-center gap-2 ${disabled ? 'text-ink-soft' : 'cursor-pointer'} ${className}`}>
      <input type="checkbox" className="size-4 shrink-0" checked={checked} disabled={disabled} onChange={(event) => onChange(event.target.checked)} />
      {label}
    </label>
  )
}

// slider with a number box, checked when you leave it
export function Slider({ label, unit, min, max, step, digits = 0, value, onChange, hint }) {
  const id = useId()
  const [draft, setDraft] = useState(null)
  const commit = () => {
    const typed = Number(draft)
    if (draft !== null && draft.trim() !== '' && Number.isFinite(typed)) onChange(Math.min(max, Math.max(min, typed)))
    setDraft(null)
  }
  return (
    <div>
      <div className="flex items-center justify-between gap-3">
        <label htmlFor={id}>{label}</label>
        <span className="flex items-center gap-2">
          <input
            type="number" min={min} max={max} step={step} aria-label={`${label} in ${unit}`}
            value={draft ?? value.toFixed(digits)}
            onChange={(event) => setDraft(event.target.value)} onBlur={commit}
            onKeyDown={(event) => event.key === 'Enter' && commit()}
            className="h-8 w-20 rounded-sm border border-line bg-panel px-2 text-right hover:border-ink-soft"
          />
          <span className="w-10 text-small text-ink-soft">{unit}</span>
        </span>
      </div>
      <input
        id={id} type="range" min={min} max={max} step={step} value={value} aria-valuetext={`${value.toFixed(digits)} ${unit}`}
        onChange={(event) => onChange(Number(event.target.value))}
        aria-describedby={hint ? `${id}-hint` : undefined} className="my-1 block w-full"
      />
      {hint && <p id={`${id}-hint`} className="text-small text-ink-soft">{hint}</p>}
    </div>
  )
}

export function Panel({ title, actions, children, className = '' }) {
  return (
    <section className={`min-w-0 rounded-sm border border-line bg-panel p-4 ${className}`}>
      {title && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2>{title}</h2>
          {actions}
        </div>
      )}
      {children}
    </section>
  )
}

// simple table
export function Table({ caption, columns, rows, rowKey, maxHeight }) {
  return (
    <div className="relative overflow-auto" style={{ maxHeight }} tabIndex={0} role="region" aria-label={caption}>
      <table className="w-full border-collapse text-small">
        <caption className="sr-only">{caption}</caption>
        <thead className="sticky top-0 bg-panel">
          <tr>
            {columns.map((c) => (
              <th key={c.key} scope="col" className={`border-b border-line px-2 py-1 align-bottom font-semibold whitespace-nowrap ${c.align === 'right' ? 'text-right' : 'text-left'}`}>
                {c.label}
                {c.unit && <span className="block font-normal text-ink-soft">{c.unit}</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={rowKey(row, index)}>
              {columns.map((c) => (
                <td key={c.key} className={`h-[34px] border-b border-line px-2 whitespace-nowrap ${c.align === 'right' ? 'text-right' : 'text-left'}`}>
                  {c.render ? c.render(row) : row[c.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
