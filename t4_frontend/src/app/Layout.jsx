// header and tabs

import { NavLink, Outlet, useSearchParams } from 'react-router'
import { ORIGINS } from '../lib/format.js'
import { SHARED, useViewState } from './viewState.js'

const PAGES = [
  ['/', 'Map'],
  ['/data', 'Data'],
  ['/charts', 'Charts'],
  ['/chimney', 'Chimney'],
  ['/operations', 'Operations'],
]

function CurrentRun() {
  const { run, runs } = useViewState()
  if (!runs.data) return null
  if (!run) return <p>No run selected</p>
  return (
    <p className="text-ink-soft">
      <span className="text-ink">{run.source_description}</span>
      <br />
      {ORIGINS[run.data_origin]}
    </p>
  )
}

export function Layout() {
  const [params] = useSearchParams()
  const shared = new URLSearchParams([...params].filter(([name]) => SHARED.includes(name))).toString()
  return (
    <>
      <a href="#main" className="sr-only focus:not-sr-only focus:p-2">
        Skip to the page content
      </a>
      <header className="flex flex-wrap items-center gap-x-4 sm:gap-x-8 border-b border-line bg-panel px-4 sm:px-6">
        <p className="py-3 text-section font-semibold">Solar Chimney Simulator</p>
        <nav aria-label="Pages" className="order-last -mx-4 w-screen overflow-x-auto px-4 sm:mx-0 sm:px-0 md:order-none md:w-auto">
          <ul className="flex gap-1">
            {PAGES.map(([path, name]) => (
              <li key={path}>
                <NavLink
                  to={{ pathname: path, search: shared }}
                  className={({ isActive }) =>
                    `block border-b-2 px-3 py-3 no-underline -outline-offset-2 ${
                      isActive
                        ? 'border-accent font-semibold text-accent'
                        : 'border-transparent text-ink hover:border-line'
                    }`
                  }
                >
                  {name}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="min-w-0 flex-1 py-2 text-right text-small">
          <CurrentRun />
        </div>
      </header>
      <main id="main" className="flex min-w-0 grow flex-col gap-4 p-4 sm:px-6">
        <Outlet />
      </main>
    </>
  )
}
