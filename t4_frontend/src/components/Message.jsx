import { useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { Button } from './controls.jsx'

// loading, empty and error text
export function Message({ title, children, tone = 'plain' }) {
  return (
    <div role={tone === 'error' ? 'alert' : 'status'} className="max-w-prose p-4">
      {title && <p className={`font-semibold ${tone === 'error' ? 'text-danger' : ''}`}>{title}</p>}
      <p className="text-ink-soft">{children}</p>
    </div>
  )
}

// message for a failed request
export function ErrorMessage({ error, title = 'This couldn’t be loaded' }) {
  const client = useQueryClient()
  const retry = () => client.refetchQueries({ predicate: (query) => query.state.status === 'error' })
  return (
    <div>
      <Message tone="error" title={title}>
        {error?.message ?? 'Reload the page to try again.'}
      </Message>
      {error?.code === 'offline' && <div className="px-4 pb-4"><Button onClick={retry}>Try again</Button></div>}
    </div>
  )
}

// shown when there is no run yet
export function NoRuns() {
  return (
    <Message title="There are no results yet">
      Go to <Link to="/operations">Operations</Link> and press Start run. It takes a few seconds.
    </Message>
  )
}
