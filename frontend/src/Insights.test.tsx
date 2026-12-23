import { act, fireEvent, screen, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { ANA, press, renderApp } from './test-app'
import { pageOf, person, REFERENCE } from './test-data'

type Answer = (params: URLSearchParams) => object | Promise<object>

const eur = (amount: string) => ({ amount, currency: 'EUR' })
const usd = (amount: string) => ({ amount, currency: 'USD' })

const SUMMARY = {
  headcount: 9544,
  total_payroll: usd('1234567890123456.78'), // too long for a JavaScript number
  rate_date: '2026-12-01',
}

function group(key: string, name: string, money: typeof eur) {
  return {
    key,
    name,
    headcount: 1204,
    minimum: money('30000.00'),
    median: money('52000.50'),
    average: money('54321.09'),
    maximum: money('250000.00'),
    total: money('65402592.36'),
  }
}

const breakdown: Answer = (params) =>
  params.get('country')
    ? { currency: 'EUR', rate_date: null, items: [group('2', 'Engineering', eur)] }
    : {
        currency: 'USD',
        rate_date: '2026-12-01',
        items: [group('DE', 'Germany', usd), group('JP', 'Japan', usd)],
      }

const DISTRIBUTION = {
  currency: 'EUR',
  bands: [
    { from: eur('40000.00'), to: eur('60000.00'), headcount: 1200 },
    { from: eur('60000.00'), to: eur('80000.00'), headcount: 0 },
    { from: eur('80000.00'), to: eur('100000.00'), headcount: 1 },
  ],
}

const OUTLIER = {
  id: 1,
  code: 'E00001',
  name: 'Ana Lang',
  country: 'Germany',
  department: 'Engineering',
  title: 'Lead Engineer',
  salary: eur('52700.00'),
  median: eur('85000.00'),
  percent_of_median: '62.0',
}

const outliers = (total: number) => ({ items: [OUTLIER], total, page: 1, page_size: 25 })

const ANSWERS: Record<string, Answer> = {
  '/api/auth/me': () => ({ email: 'hr.manager@acme.example' }),
  '/api/reference': () => REFERENCE,
  '/api/employees': () => pageOf([person('Ana Lang')]),
  '/api/employees/1': () => ANA,
  '/api/employees/1/salaries': () => ({ items: [] }),
  '/api/insights/summary': () => SUMMARY,
  '/api/insights/breakdown': breakdown,
  '/api/insights/distribution': () => DISTRIBUTION,
  '/api/insights/outliers': () => outliers(60),
}

const SECTIONS = [
  { section: 'Totals', path: '/api/insights/summary', shows: '9,544' },
  { section: 'Pay breakdown', path: '/api/insights/breakdown', shows: 'EUR 52,000.50' },
  { section: 'Pay distribution', path: '/api/insights/distribution', shows: '1,200 people' },
  { section: 'Outliers', path: '/api/insights/outliers', shows: 'Ana Lang' },
]

const failure = (status: number) => new Response('{}', { status })

/** Opens the app, signed in, and returns every request to the insights so far. */
function open(url: string, answers: Record<string, Answer> = {}) {
  window.history.replaceState(null, '', url)
  const requests: { path: string; params: URLSearchParams }[] = []
  const all = { ...ANSWERS, ...answers }
  vi.stubGlobal('fetch', async (address: string) => {
    const { pathname, searchParams } = new URL(address, 'http://app')
    if (!all[pathname]) throw new Error(`Unexpected request: ${address}`)
    if (pathname.startsWith('/api/insights/')) {
      requests.push({ path: pathname, params: searchParams })
    }
    const answer = await all[pathname](searchParams)
    return answer instanceof Response ? answer : Response.json(answer)
  })
  renderApp()
  return requests
}

const section = (name: string) => screen.getByRole('region', { name })

async function expectLoaded(name: string, text: string) {
  await vi.waitFor(() => expect(section(name)).toHaveTextContent(text))
}

function choose(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
}

/** A section's table, with each row's cells under the name of their column. */
function rowsOf(name: string) {
  const [head, ...body] = within(section(name)).getAllByRole('row') as HTMLTableRowElement[]
  const texts = (row: HTMLTableRowElement) =>
    [...row.cells].map((cell) => cell.textContent.replace(/\s+/g, ' ').trim())
  const columns = texts(head)
  return body.map((row) =>
    Object.fromEntries(texts(row).map((text, index) => [columns[index], text])),
  )
}

test('the header leads to the insights and back, and marks the current page', async () => {
  open('/')
  await screen.findByRole('heading', { name: 'Employees' })
  const link = (name: string) =>
    within(screen.getByRole('navigation', { name: 'Main' })).getByRole('link', { name })
  expect(link('Employees')).toHaveAttribute('aria-current', 'page')
  expect(link('Insights')).not.toHaveAttribute('aria-current')

  fireEvent.click(link('Insights'))

  expect(await screen.findByRole('heading', { name: 'Insights' })).toHaveFocus()
  expect(window.location.pathname).toBe('/insights')
  expect(link('Insights')).toHaveAttribute('aria-current', 'page')
  expect(link('Employees')).not.toHaveAttribute('aria-current')

  fireEvent.click(link('Employees'))

  expect(await screen.findByRole('heading', { name: 'Employees' })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/')
})

test('totals show the headcount and the exact payroll with its rate date', async () => {
  open('/insights')

  await expectLoaded('Totals', '9,544')
  expect(section('Totals')).toHaveTextContent('USD 1,234,567,890,123,456.78')
  expect(section('Totals')).toHaveTextContent(/fixed rates from 1 Dec 2026/)
})

test('filters combine in the address and reach every section', async () => {
  const requests = open('/insights?page=2')
  await screen.findByRole('option', { name: 'Japan' })
  // These belong to the employee list, and would do nothing here.
  expect(screen.queryByLabelText('Search by name or code')).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Status')).not.toBeInTheDocument()

  choose('Country', 'JP')
  choose('Department', '2')
  choose('Job title', '3')

  expect(window.location.search).toBe('?country=JP&department=2&title=3') // from page 1
  await vi.waitFor(() => {
    for (const { path } of SECTIONS) {
      const last = requests.filter((request) => request.path === path).at(-1)
      expect(Object.fromEntries(last?.params ?? [])).toMatchObject({
        country: 'JP',
        department: '2',
        title: '3',
      })
    }
  })
})

test('opening an address restores the filters, the grouping and the page', async () => {
  const requests = open('/insights?country=DE&department=2&title=3&by=title&page=2')
  await screen.findByRole('option', { name: 'Japan' })

  expect(screen.getByLabelText('Country')).toHaveValue('DE')
  expect(screen.getByLabelText('Department')).toHaveValue('2')
  expect(screen.getByLabelText('Job title')).toHaveValue('3')
  expect(screen.getByLabelText('Group by')).toHaveValue('title')
  expect(await screen.findByText(/^26.50 of 60$/)).toBeInTheDocument()
  const sent = (path: string) => requests.find((request) => request.path === path)?.params
  expect(sent('/api/insights/breakdown')?.get('by')).toBe('title')
  expect(sent('/api/insights/outliers')?.get('page')).toBe('2')
})

test('the breakdown shows each group in USD and says that it was converted', async () => {
  open('/insights')
  await expectLoaded('Pay breakdown', 'Germany')

  const numbers = {
    Headcount: '1,204',
    Minimum: 'USD 30,000.00',
    Median: 'USD 52,000.50',
    Average: 'USD 54,321.09',
    Maximum: 'USD 250,000.00',
    Total: 'USD 65,402,592.36',
  }
  expect(rowsOf('Pay breakdown')).toEqual([
    { Country: 'Germany', ...numbers },
    { Country: 'Japan', ...numbers },
  ])
  expect(section('Pay breakdown')).toHaveTextContent(
    'Amounts are converted to USD at fixed rates from 1 Dec 2026.',
  )
})

test('within a country, the breakdown says that nothing was converted', async () => {
  open('/insights?country=DE&by=department')
  await expectLoaded('Pay breakdown', 'Engineering')

  expect(rowsOf('Pay breakdown')).toMatchObject([
    { Department: 'Engineering', Median: 'EUR 52,000.50' },
  ])
  expect(section('Pay breakdown')).toHaveTextContent('Amounts are in EUR, not converted.')
})

test('the grouping starts with the country, and can be changed', async () => {
  const requests = open('/insights')
  await expectLoaded('Pay breakdown', 'Germany')
  const asked = () =>
    requests.filter(({ path }) => path.endsWith('breakdown')).map(({ params }) => params.get('by'))
  expect(asked()).toEqual(['country'])
  expect(screen.getByLabelText('Group by')).toHaveValue('country')

  choose('Group by', 'department')

  await vi.waitFor(() => expect(asked()).toEqual(['country', 'department']))
  expect(new URLSearchParams(window.location.search).get('by')).toBe('department')
})

test('the distribution asks for a country, then shows every band as text', async () => {
  const requests = open('/insights')
  const prompt = 'Choose a country to see how pay is distributed.'
  await expectLoaded('Pay distribution', prompt)
  await screen.findByRole('option', { name: 'Germany' })
  await expectLoaded('Outliers', 'Ana Lang')
  expect(requests.map(({ path }) => path)).not.toContain('/api/insights/distribution')

  choose('Country', 'DE')

  await expectLoaded('Pay distribution', '1,200 people')
  const bands = within(section('Pay distribution')).getAllByRole('listitem')
  expect(bands.map((band) => band.textContent.replace(/\s+/g, ' ').trim())).toEqual([
    'EUR 40,000.00 to under EUR 60,000.00: 1,200 people',
    'EUR 60,000.00 to under EUR 80,000.00: 0 people',
    'EUR 80,000.00 to under EUR 100,000.00: 1 person',
  ])

  choose('Country', '')

  await expectLoaded('Pay distribution', prompt)
  expect(within(section('Pay distribution')).queryByRole('listitem')).not.toBeInTheDocument()
})

test('outliers show their pay beside the median, and what the list means', async () => {
  open('/insights')
  await expectLoaded('Outliers', 'Ana Lang')

  expect(rowsOf('Outliers')).toMatchObject([
    {
      Name: 'Ana Lang',
      Country: 'Germany',
      Department: 'Engineering',
      'Job title': 'Lead Engineer',
      Salary: 'EUR 52,700.00',
      Median: 'EUR 85,000.00',
    },
  ])
  expect(section('Outliers')).toHaveTextContent('62.0% of the median')
  for (const part of [
    /below 80% or above 120% of the median/,
    /same job title and country/,
    /at least 5 people/,
    /people to look at, not mistakes/,
  ]) {
    expect(section('Outliers')).toHaveTextContent(part)
  }
})

test('an outlier opens the employee, and the way back keeps the address', async () => {
  const search = '?country=DE&by=title&page=2'
  open(`/insights${search}`)

  fireEvent.click(await screen.findByRole('link', { name: 'Ana Lang' }))

  expect(await screen.findByRole('heading', { name: 'Ana Lang' })).toHaveFocus()
  expect(window.location.pathname).toBe('/employees/1')

  fireEvent.click(screen.getByRole('link', { name: 'Back to insights' }))

  expect(await screen.findByRole('heading', { name: 'Insights' })).toBeInTheDocument()
  expect(window.location.pathname + window.location.search).toBe(`/insights${search}`)
})

test('the next page of outliers is in the address', async () => {
  const requests = open('/insights?country=DE')
  await expectLoaded('Outliers', 'Ana Lang')

  fireEvent.click(screen.getByRole('button', { name: 'Go to next page' }))

  expect(await screen.findByText(/^26.50 of 60$/)).toBeInTheDocument()
  expect(window.location.search).toBe('?country=DE&page=2')
  await vi.waitFor(() => {
    const last = requests.filter(({ path }) => path.endsWith('outliers')).at(-1)
    expect(last?.params.get('page')).toBe('2')
  })
})

test('a page of outliers past the end offers the first page', async () => {
  open('/insights?page=9', {
    '/api/insights/outliers': (params) =>
      params.get('page') === '9' ? { ...outliers(60), items: [] } : outliers(60),
  })
  await expectLoaded('Outliers', 'There is nobody on this page.')

  press(screen.getByRole('button', { name: 'First page' }))

  await expectLoaded('Outliers', 'Ana Lang')
  expect(window.location.search).toBe('')
})

test('every section says so when nobody matches, and the filters can be cleared', async () => {
  const unlessFiltered =
    (empty: object, answer: Answer): Answer =>
    (params) =>
      params.has('country') ? empty : answer(params)
  open('/insights?country=JP&department=2', {
    '/api/insights/summary': unlessFiltered(
      { headcount: 0, total_payroll: usd('0.00'), rate_date: '2026-12-01' },
      () => SUMMARY,
    ),
    '/api/insights/breakdown': unlessFiltered(
      { currency: 'JPY', rate_date: null, items: [] },
      breakdown,
    ),
    '/api/insights/distribution': () => ({ currency: 'JPY', bands: [] }),
    '/api/insights/outliers': unlessFiltered({ ...outliers(0), items: [] }, () => outliers(60)),
  })

  await expectLoaded('Totals', 'USD 0.00')
  await expectLoaded('Pay breakdown', 'No employees match.')
  await expectLoaded('Pay distribution', 'No employees match.')
  await expectLoaded('Outliers', 'Nobody is far from the median.')

  press(screen.getByRole('button', { name: 'Clear filters' }))

  await expectLoaded('Totals', '9,544')
  expect(window.location.search).toBe('')
  // The button has gone, and would have taken the keyboard focus with it.
  expect(screen.getByRole('heading', { name: 'Insights' })).toHaveFocus()
})

test.each(SECTIONS)('$section loads and fails on its own', async ({ section: name, path, shows }) => {
  let answerNow = () => {}
  const held = new Promise<void>((resolve) => (answerNow = resolve))
  let working = false
  const requests = open('/insights?country=DE', {
    [path]: async (params) => {
      await held
      return working ? ANSWERS[path](params) : failure(500)
    },
  })
  const others = SECTIONS.filter((other) => other.section !== name)

  for (const other of others) await expectLoaded(other.section, other.shows)
  expect(within(section(name)).getByRole('progressbar')).toBeInTheDocument()

  await act(async () => answerNow())
  expect(await within(section(name)).findByRole('alert')).toHaveTextContent('could not be loaded')
  expect(screen.getAllByRole('alert')).toHaveLength(1)
  for (const other of others) expect(section(other.section)).toHaveTextContent(other.shows)

  working = true
  requests.length = 0
  press(within(section(name)).getByRole('button', { name: 'Try again' }))

  await expectLoaded(name, shows)
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(requests.map((request) => request.path)).toEqual([path])
  expect(document.body).not.toHaveFocus() // the button has gone
})

test('filters that failed to load can be tried again', async () => {
  let working = false
  open('/insights', { '/api/reference': () => (working ? REFERENCE : failure(500)) })
  expect(await screen.findByRole('alert')).toHaveTextContent('filters could not be loaded')
  await expectLoaded('Totals', '9,544')

  working = true
  press(screen.getByRole('button', { name: 'Try again' }))

  expect(await screen.findByRole('option', { name: 'Japan' })).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('an address the API refuses says so and offers to clear the filters', async () => {
  const refuse: Answer = (params) => (params.has('department') ? failure(422) : SUMMARY)
  open('/insights?department=x', { '/api/insights/summary': refuse })
  await expectLoaded('Totals', 'not valid')

  press(screen.getByRole('button', { name: 'Clear filters' }))

  await expectLoaded('Totals', '9,544')
  expect(window.location.search).toBe('')
})

test.each(SECTIONS)('a session that ended while loading $section returns to the login form', async ({ path }) => {
  open('/insights?country=DE', { [path]: () => failure(401) })

  expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument()
  expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  expect(screen.queryByText('Ana Lang')).not.toBeInTheDocument()
})
