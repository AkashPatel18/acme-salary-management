import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import App from './App'

const REFERENCE = {
  countries: [
    { code: 'DE', name: 'Germany', currency: 'EUR' },
    { code: 'JP', name: 'Japan', currency: 'JPY' },
  ],
  departments: [{ id: 2, name: 'Engineering' }],
  titles: [{ id: 3, name: 'Lead Engineer' }],
  currencies: [{ code: 'EUR', minor_units: 2, usd_rate: '1.100000', rate_date: '2026-12-01' }],
}

function person(name: string, changes = {}) {
  return {
    id: 1,
    code: 'E00001',
    name,
    country: 'Germany',
    department: 'Engineering',
    title: 'Lead Engineer',
    hired_on: '2024-03-01',
    deactivated_on: null,
    salary: { amount: '85000.00', currency: 'EUR' },
    ...changes,
  }
}

function pageOf(items: object[], total = items.length) {
  return Response.json({ items, total, page: 1, page_size: 25 })
}

type Answer = (params: URLSearchParams) => Response | Promise<Response>

/** Opens the app, signed in. `answer` stands in for GET /api/employees. */
function open(url: string, answer: Answer, reference = () => Response.json(REFERENCE)) {
  window.history.replaceState(null, '', url)
  const requests: string[] = []
  vi.stubGlobal('fetch', async (path: string) => {
    if (path === '/api/auth/me') return Response.json({ email: 'hr.manager@acme.example' })
    if (path === '/api/reference') return reference()
    const { pathname, searchParams } = new URL(path, 'http://app')
    if (pathname !== '/api/employees') throw new Error(`Unexpected request: ${path}`)
    requests.push(searchParams.toString())
    return answer(searchParams)
  })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <App />
    </QueryClientProvider>,
  )
  return requests
}

/** Names the person after the request, so that a test can see which answer is shown. */
const echo: Answer = (params) => pageOf([person(`[${params}]`)], 60)

function select(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
}

function type(text: string) {
  fireEvent.change(screen.getByLabelText('Search by name or code'), { target: { value: text } })
}

test('shows each person with code, date and salary in their own currency', async () => {
  open('/', () =>
    pageOf(
      [
        person('Ana Lang', { salary: { amount: '999999999999.99', currency: 'EUR' } }),
        person('Kenji Ito', {
          id: 2,
          code: 'E00002',
          deactivated_on: '2025-06-30',
          salary: { amount: '8250000', currency: 'JPY' },
        }),
        person('Mei Tan', { id: 3, code: 'E00003', salary: null }),
      ],
      9544,
    ),
  )

  const ana = (await screen.findByText('Ana Lang')).closest('tr')!
  expect(ana).toHaveTextContent('E00001')
  expect(ana).toHaveTextContent('1 Mar 2024')
  expect(ana).toHaveTextContent(/EUR\s999,999,999,999\.99/)
  const kenji = screen.getByText('Kenji Ito').closest('tr')!
  expect(kenji).toHaveTextContent(/JPY\s8,250,000(?!\.)/)
  expect(kenji).toHaveTextContent('Left 30 Jun 2025')
  expect(screen.getByText('Mei Tan').closest('tr')).toHaveTextContent('Not started')
  expect(screen.getByText('9,544 employees')).toBeInTheDocument()
  expect(screen.getByText(/USD.*fixed rates.*1 Dec 2026/)).toBeInTheDocument()
})

test('signing in or opening the page puts the focus on its heading', async () => {
  open('/', echo)

  expect(await screen.findByRole('heading', { name: 'Employees' })).toHaveFocus()
})

test('typing searches once, after a pause, from page 1', async () => {
  const requests = open('/?country=DE&page=2', echo)
  await screen.findByText('[country=DE&page=2]')

  type('a')
  type('an')
  type('ana')

  expect(await screen.findByText('[country=DE&q=ana]')).toBeInTheDocument()
  expect(requests).toEqual(['country=DE&page=2', 'country=DE&q=ana'])
  expect(window.location.search).toBe('?country=DE&q=ana')
})

test('filters combine in the address and return to page 1', async () => {
  open('/?page=2', echo)
  await screen.findByText('[page=2]')
  await screen.findByRole('option', { name: 'Japan' })

  select('Country', 'JP')
  select('Department', '2')
  select('Job title', '3')
  select('Status', 'all')

  const expected = 'country=JP&department=2&title=3&status=all'
  expect(await screen.findByText(`[${expected}]`)).toBeInTheDocument()
  expect(window.location.search).toBe(`?${expected}`)
})

test('opening an address restores the search, filters, sort and page', async () => {
  open('/?q=ana&country=JP&department=2&title=3&status=inactive&sort=-salary&page=2', echo)
  await screen.findByRole('option', { name: 'Japan' })

  expect(screen.getByLabelText('Search by name or code')).toHaveValue('ana')
  expect(screen.getByLabelText('Country')).toHaveValue('JP')
  expect(screen.getByLabelText('Department')).toHaveValue('2')
  expect(screen.getByLabelText('Job title')).toHaveValue('3')
  expect(screen.getByLabelText('Status')).toHaveValue('inactive')
  expect(screen.getByRole('columnheader', { name: /Salary/ })).toHaveAttribute(
    'aria-sort',
    'descending',
  )
  expect(await screen.findByText(/^26.50 of 60$/)).toBeInTheDocument()
})

test('Back restores the earlier search, in the box as well', async () => {
  open('/?q=ana', echo)
  await screen.findByText('[q=ana]')
  type('bo')
  await screen.findByText('[q=bo]')

  act(() => window.history.back())

  expect(await screen.findByText('[q=ana]')).toBeInTheDocument()
  expect(screen.getByLabelText('Search by name or code')).toHaveValue('ana')
})

test('column headings sort, then reverse, and say so', async () => {
  open('/', echo)
  await screen.findByText('[]')
  const heading = (name: string) => screen.getByRole('columnheader', { name: new RegExp(name) })
  expect(heading('Name')).toHaveAttribute('aria-sort', 'ascending')

  fireEvent.click(within(heading('Hired')).getByRole('button'))
  await screen.findByText('[sort=hired_on]')
  expect(heading('Hired')).toHaveAttribute('aria-sort', 'ascending')
  expect(heading('Name')).not.toHaveAttribute('aria-sort', 'ascending')

  fireEvent.click(within(heading('Hired')).getByRole('button'))
  await screen.findByText('[sort=-hired_on]')
  expect(heading('Hired')).toHaveAttribute('aria-sort', 'descending')
})

test('the previous rows stay until the next page arrives', async () => {
  let release = () => {}
  const held = new Promise<void>((resolve) => (release = resolve))
  open('/', async (params) => {
    if (params.has('page')) await held
    return echo(params)
  })
  await screen.findByText('[]')

  fireEvent.click(screen.getByRole('button', { name: 'Go to next page' }))

  expect(await screen.findByRole('progressbar')).toBeInTheDocument()
  expect(screen.getByText('[]')).toBeInTheDocument()
  release()
  expect(await screen.findByText('[page=2]')).toBeInTheDocument()
  expect(screen.queryByText('[]')).not.toBeInTheDocument()
})

test('a late reply to an old search does not replace the new result', async () => {
  let release = () => {}
  const held = new Promise<void>((resolve) => (release = resolve))
  const requests = open('/', async (params) => {
    if (params.get('q') === 'old') await held
    return echo(params)
  })
  await screen.findByText('[]')
  type('old')
  await vi.waitFor(() => expect(requests).toContain('q=old'))
  type('new')
  await screen.findByText('[q=new]')

  await act(async () => {
    release()
    await new Promise((resolve) => setTimeout(resolve, 20))
  })

  expect(screen.getByText('[q=new]')).toBeInTheDocument()
  expect(screen.queryByText('[q=old]')).not.toBeInTheDocument()
})

test('no match says so and offers to clear the filters', async () => {
  open('/?q=zzz&country=DE', (params) => (params.has('q') ? pageOf([]) : echo(params)))
  expect(await screen.findByText('No employees match.')).toBeInTheDocument()

  const clear = screen.getByRole('button', { name: 'Clear filters' })
  clear.focus()
  fireEvent.click(clear)

  expect(await screen.findByText('[]')).toBeInTheDocument()
  expect(screen.getByLabelText('Search by name or code')).toHaveValue('')
  expect(window.location.search).toBe('')
  // The button has gone, and would have taken the keyboard focus with it.
  expect(screen.getByRole('heading', { name: 'Employees' })).toHaveFocus()
})

test('clearing the filters also drops a search still being typed', async () => {
  const requests = open('/?country=DE', () => pageOf([]))
  await screen.findByText('No employees match.')

  type('ana')
  fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
  await act(() => new Promise((resolve) => setTimeout(resolve, 350))) // the typing pause

  expect(window.location.search).toBe('')
  expect(screen.getByLabelText('Search by name or code')).toHaveValue('')
  expect(requests).toEqual(['country=DE', ''])
})

test('Back also drops a search still being typed', async () => {
  open('/', echo)
  await screen.findByText('[]')
  select('Status', 'all')
  await screen.findByText('[status=all]')

  type('ana')
  act(() => window.history.back())
  await screen.findByText('[]')
  await act(() => new Promise((resolve) => setTimeout(resolve, 350)))

  expect(window.location.search).toBe('')
})

test('filters that failed to load can be tried again', async () => {
  let working = false
  open('/', echo, () =>
    working ? Response.json(REFERENCE) : new Response(null, { status: 500 }),
  )
  expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded')

  working = true
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

  expect(await screen.findByRole('option', { name: 'Japan' })).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('a page past the end offers the first page', async () => {
  open('/?country=DE&page=9', (params) => (params.has('page') ? pageOf([], 60) : echo(params)))
  expect(await screen.findByText('There is nobody on this page.')).toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: 'First page' }))

  expect(await screen.findByText('[country=DE]')).toBeInTheDocument()
})

test('a failed request can be tried again', async () => {
  let working = false
  open('/', (params) => (working ? echo(params) : new Response(null, { status: 500 })))
  expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded')

  working = true
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

  expect(await screen.findByText('[]')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('an address the API refuses offers to clear the filters', async () => {
  open('/?page=x', (params) => (params.has('page') ? new Response(null, { status: 422 }) : echo(params)))
  expect(await screen.findByRole('alert')).toHaveTextContent('not valid')

  fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))

  expect(await screen.findByText('[]')).toBeInTheDocument()
})

test('a session that ended returns to the login form', async () => {
  let ended = false
  open('/', (params) => (ended ? new Response(null, { status: 401 }) : echo(params)))
  await screen.findByText('[]')

  ended = true
  fireEvent.click(screen.getByRole('button', { name: 'Go to next page' }))

  expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument()
  expect(screen.queryByText('[]')).not.toBeInTheDocument()
})
