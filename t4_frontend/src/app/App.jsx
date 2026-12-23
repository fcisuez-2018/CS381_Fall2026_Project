// routes and query setup

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy, Suspense } from 'react'
import { createBrowserRouter, Link, RouterProvider } from 'react-router'
import { Message } from '../components/Message.jsx'
import { ChartsPage } from '../features/charts/ChartsPage.jsx'
import { DataPage } from '../features/data/DataPage.jsx'
import { MapPage } from '../features/map/MapPage.jsx'
import { OperationsPage } from '../features/operations/OperationsPage.jsx'
import { Layout } from './Layout.jsx'

const ChimneyPage = lazy(() => import('../features/chimney/ChimneyPage.jsx'))

const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000, refetchOnWindowFocus: false,
      // only retry when the connection is lost
      retry: (count, error) => error.code === 'offline' && count < 1,
    },
  },
})

const router = createBrowserRouter([
  {
    element: <Layout />,
    errorElement: (
      <Message title="This page stopped working">
        Reload the page. If it happens again, go back to the <a href="/">map</a>.
      </Message>
    ),
    children: [
      { path: '/', element: <MapPage /> },
      { path: '/data', element: <DataPage /> },
      { path: '/charts', element: <ChartsPage /> },
      {
        path: '/chimney',
        element: (
          <Suspense fallback={<Message>Loading the 3D plant…</Message>}>
            <ChimneyPage />
          </Suspense>
        ),
      },
      { path: '/operations', element: <OperationsPage /> },
      {
        path: '*',
        element: (
          <Message title="There is no page at this address">
            Go to the <Link to="/">map</Link>.
          </Message>
        ),
      },
    ],
  },
])

export function App() {
  return (
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
}
