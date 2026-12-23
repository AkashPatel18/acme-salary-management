import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import SystemStatus from './SystemStatus'

function renderStatus(fetchResult: Promise<Response>) {
  const fetchMock = vi.fn(() => fetchResult)
  vi.stubGlobal('fetch', fetchMock)
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SystemStatus />
    </QueryClientProvider>,
  )
  return fetchMock
}

test('shows a loading state, then that the system is online', async () => {
  const fetchMock = renderStatus(
    Promise.resolve(Response.json({ status: 'ok', database: 'ok' })),
  )

  expect(screen.getByText('Checking system status…')).toBeInTheDocument()
  expect(await screen.findByText('System online')).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledWith('/api/health')
})

test('shows an error when the health check fails', async () => {
  renderStatus(
    Promise.resolve(
      Response.json({ status: 'error', database: 'unavailable' }, { status: 503 }),
    ),
  )

  expect(await screen.findByText('System unavailable')).toBeInTheDocument()
})
