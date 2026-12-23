import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import App from './App'
import { pageOf, person, REFERENCE } from './test-data'

const ANA = person('Ana Lang', { department_id: 2, title_id: 3 })

type Answers = Record<string, () => Response | Promise<Response>>

/** Opens the app, signed in. `answers` maps requests, such as "GET /api/employees/1". */
function open(url: string, answers: Answers) {
  window.history.replaceState(null, '', url)
  const changes: { request: string; body: unknown }[] = []
  const all: Answers = {
    'GET /api/auth/me': () => Response.json({ email: 'hr.manager@acme.example' }),
    'GET /api/reference': () => Response.json(REFERENCE),
    'GET /api/employees/1': () => Response.json(ANA),
    ...answers,
  }
  vi.stubGlobal('fetch', async (path: string, init: RequestInit = {}) => {
    const request = `${init.method ?? 'GET'} ${path.split('?')[0]}`
    if (!all[request]) throw new Error(`Unexpected request: ${request}`)
    if (init.method) changes.push({ request, body: JSON.parse(String(init.body)) })
    return all[request]()
  })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <App />
    </QueryClientProvider>,
  )
  return changes
}

function invalid(messages: Record<string, string>) {
  const detail = Object.entries(messages).map(([field, msg]) => ({
    type: 'value_error',
    loc: ['body', field],
    msg,
  }))
  return Response.json({ detail }, { status: 422 })
}

const field = (label: string) => screen.getByLabelText(new RegExp(`^${label}`))

/** Clicking a button also moves the focus to it in a browser, but not in jsdom. */
function press(button: HTMLElement) {
  button.focus()
  fireEvent.click(button)
}

const click = (name: string) => press(screen.getByRole('button', { name }))

function type(values: Record<string, string>) {
  for (const [label, value] of Object.entries(values)) {
    fireEvent.change(field(label), { target: { value } })
  }
}

const TYPED = {
  'Employee code': 'E7',
  'Full name': 'Ana Lang',
  Country: 'DE',
  Department: '2',
  'Job title': '3',
  'Hire date': '2024-03-01',
  'Annual gross salary': '85000.10',
}

async function fillAddForm() {
  await screen.findByRole('button', { name: 'Add employee' })
  type(TYPED)
}

function expectTypedValuesKept() {
  for (const [label, value] of Object.entries(TYPED)) expect(field(label)).toHaveValue(value)
}

test('a name opens the employee, and the way back keeps the search and filters', async () => {
  open('/?q=ana&country=DE', { 'GET /api/employees': () => pageOf([person('Ana Lang')]) })

  fireEvent.click(await screen.findByRole('link', { name: 'Ana Lang' }))

  expect(await screen.findByRole('heading', { name: 'Ana Lang' })).toHaveFocus()
  expect(window.location.pathname).toBe('/employees/1')
  for (const text of ['E00001', 'Germany', 'Engineering', 'Lead Engineer', '1 Mar 2024']) {
    expect(screen.getByText(text)).toBeInTheDocument()
  }
  expect(screen.getByText(/EUR\s85,000\.00/)).toBeInTheDocument()

  fireEvent.click(screen.getByRole('link', { name: 'Back to employees' }))

  expect(await screen.findByRole('heading', { name: 'Employees' })).toBeInTheDocument()
  expect(window.location.search).toBe('?q=ana&country=DE')
})

test.each([
  { url: '/employees/9', status: 404 },
  { url: '/employees/x', status: 422 },
])('$url says that there is no such employee', async ({ url, status }) => {
  open(url, { [`GET /api${url}`]: () => new Response('{}', { status }) })

  expect(await screen.findByRole('heading', { name: 'Not found' })).toHaveFocus()
  expect(screen.getByRole('link', { name: 'Back to employees' })).toBeInTheDocument()
})

test('an employee that failed to load can be tried again', async () => {
  let working = false
  open('/employees/1', {
    'GET /api/employees/1': () =>
      working ? Response.json(ANA) : new Response('{}', { status: 500 }),
  })
  expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded')

  working = true
  click('Try again')

  expect(await screen.findByRole('heading', { name: 'Ana Lang' })).toBeInTheDocument()
})

test('adding someone sends what was typed, then shows and confirms it', async () => {
  const changes = open('/', {
    'GET /api/employees': () => pageOf([]),
    'POST /api/employees': () => Response.json(ANA, { status: 201 }),
  })
  fireEvent.click(await screen.findByRole('link', { name: 'Add employee' }))
  await fillAddForm()
  expect(screen.getByLabelText(/^Annual gross salary \(EUR\)/)).toBeInTheDocument()

  click('Add employee')

  expect(await screen.findByRole('heading', { name: 'Ana Lang' })).toHaveFocus()
  expect(screen.getByText('Ana Lang was added.')).toBeInTheDocument()
  expect(window.location.pathname).toBe('/employees/1')
  expect(changes).toEqual([
    {
      request: 'POST /api/employees',
      body: {
        code: 'E7',
        name: 'Ana Lang',
        country: 'DE',
        department: '2',
        title: '3',
        hired_on: '2024-03-01',
        salary: '85000.10',
      },
    },
  ])
})

test('empty fields are named without asking the server', async () => {
  const changes = open('/employees/new', {})
  await fillAddForm()
  type({ 'Full name': ' ', 'Annual gross salary': '' })

  click('Add employee')

  expect(field('Full name')).toHaveAccessibleDescription('Fill in this field')
  expect(field('Annual gross salary')).toHaveAccessibleDescription('Fill in this field')
  expect(field('Employee code')).toBeValid()
  expect(field('Full name')).toHaveFocus()
  expect(changes).toEqual([])
})

test('errors from the server appear beside their fields, and typed values stay', async () => {
  open('/employees/new', {
    'POST /api/employees': () => invalid({ salary: 'Too many decimals', country: 'Unknown' }),
  })
  await fillAddForm()

  click('Add employee')

  await vi.waitFor(() => expect(field('Country')).toHaveFocus()) // the first on the page
  expect(field('Country')).toBeInvalid()
  expect(field('Country')).toHaveAccessibleDescription('Unknown')
  expect(field('Annual gross salary')).toHaveAccessibleDescription('Too many decimals')
  expectTypedValuesKept()
})

test('a code that is taken is explained beside the code', async () => {
  open('/employees/new', {
    'POST /api/employees': () =>
      Response.json({ detail: 'This code is already used' }, { status: 409 }),
  })
  await fillAddForm()

  click('Add employee')

  await vi.waitFor(() => expect(field('Employee code')).toHaveFocus())
  expect(field('Employee code')).toHaveAccessibleDescription('This code is already used')
  expectTypedValuesKept()
})

test('a save that fails says so, and typed values stay', async () => {
  open('/employees/new', {
    'POST /api/employees': () => new Response('Bad gateway', { status: 502 }),
  })
  await fillAddForm()

  click('Add employee')

  expect(await screen.findByRole('alert')).toHaveTextContent('could not be saved')
  expectTypedValuesKept()
})

test('a second click while saving sends nothing and keeps the focus', async () => {
  let release = () => {}
  const held = new Promise<void>((resolve) => (release = resolve))
  const changes = open('/employees/new', {
    'POST /api/employees': async () => {
      await held
      return new Response('{}', { status: 500 })
    },
  })
  await fillAddForm()
  const button = screen.getByRole('button', { name: 'Add employee' })
  button.focus()

  fireEvent.click(button)
  fireEvent.click(button) // at once, before the page has been drawn again
  await act(() => new Promise((resolve) => setTimeout(resolve, 20)))
  fireEvent.click(button)

  expect(button).toBeEnabled()
  release()
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(button).toHaveFocus()
  expect(changes).toHaveLength(1)
})

test('editing sends only name, department and title, and explains the rest', async () => {
  const changes = open('/employees/1', {
    'PATCH /api/employees/1': () => Response.json({ ...ANA, name: 'Ana Koh' }),
  })
  await screen.findByRole('heading', { name: 'Ana Lang' })

  click('Edit')

  expect(await screen.findByRole('heading', { name: 'Edit Ana Lang' })).toHaveFocus()
  expect(await screen.findByLabelText(/^Department/)).toHaveValue('2')
  expect(field('Job title')).toHaveValue('3')
  for (const label of ['Employee code', 'Country', 'Hire date', 'Annual gross salary']) {
    expect(field(label)).toHaveAttribute('readonly')
    expect(field(label)).toHaveAccessibleDescription(/\w/)
  }

  type({ 'Full name': 'Ana Koh' })
  click('Save')

  expect(await screen.findByRole('heading', { name: 'Ana Koh' })).toHaveFocus()
  expect(screen.getByText('Changes saved.')).toBeInTheDocument()
  expect(changes).toEqual([
    {
      request: 'PATCH /api/employees/1',
      body: { name: 'Ana Koh', department: '2', title: '3' },
    },
  ])
})

test('cancelling an edit changes nothing and returns to the employee', async () => {
  const changes = open('/employees/1', {})
  await screen.findByRole('heading', { name: 'Ana Lang' })
  click('Edit')
  await screen.findByLabelText(/^Full name/)
  type({ 'Full name': 'Someone' })

  click('Cancel')

  expect(await screen.findByRole('heading', { name: 'Ana Lang' })).toHaveFocus()
  expect(changes).toEqual([])
})

test('after a change, the list never shows the old data', async () => {
  let name = 'Ana Lang'
  open('/', {
    'GET /api/employees': () => pageOf([person(name)]),
    'GET /api/employees/1': () => Response.json({ ...ANA, name }),
    'PATCH /api/employees/1': () => {
      name = 'Ana Koh'
      return Response.json({ ...ANA, name })
    },
  })
  fireEvent.click(await screen.findByRole('link', { name: 'Ana Lang' }))
  await screen.findByRole('heading', { name: 'Ana Lang' })
  click('Edit')
  await screen.findByRole('button', { name: 'Save' })
  click('Save')
  await screen.findByText('Changes saved.')

  fireEvent.click(screen.getByRole('link', { name: 'Back to employees' }))

  expect(screen.queryByText('Ana Lang')).not.toBeInTheDocument()
  expect(await screen.findByRole('link', { name: 'Ana Koh' })).toBeInTheDocument()
})

test('deactivating asks for the leaving date and warns that it is final', async () => {
  let answer = () => invalid({ deactivated_on: 'This date is in the future' })
  const changes = open('/employees/1', { 'POST /api/employees/1/deactivate': () => answer() })
  await screen.findByRole('heading', { name: 'Ana Lang' })
  click('Deactivate')
  const dialog = within(await screen.findByRole('dialog', { name: 'Deactivate Ana Lang?' }))
  expect(dialog.getByText(/cannot be undone in the app/)).toBeInTheDocument()
  const confirm = dialog.getByRole('button', { name: 'Deactivate' })

  press(confirm)
  expect(field('Leaving date')).toHaveAccessibleDescription('Fill in this field')
  type({ 'Leaving date': '2099-01-01' })
  press(confirm)
  await vi.waitFor(() =>
    expect(field('Leaving date')).toHaveAccessibleDescription('This date is in the future'),
  )
  answer = () => Response.json({ ...ANA, deactivated_on: '2025-06-30' })
  type({ 'Leaving date': '2025-06-30' })
  press(confirm)

  expect(await screen.findByText('Ana Lang was deactivated.')).toBeInTheDocument()
  expect(screen.getByText('30 Jun 2025')).toBeInTheDocument()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Deactivate' })).not.toBeInTheDocument()
  // The button has gone, and would have taken the keyboard focus with it.
  expect(screen.getByRole('heading', { name: 'Ana Lang' })).toHaveFocus()
  expect(changes.map(({ body }) => body)).toEqual([
    { deactivated_on: '2099-01-01' },
    { deactivated_on: '2025-06-30' },
  ])
})
