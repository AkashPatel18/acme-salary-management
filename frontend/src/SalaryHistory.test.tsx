import { act, fireEvent, screen, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { ANA, click, field, invalid, open, press, type } from './test-app'
import { pageOf, person } from './test-data'

const HISTORY = 'GET /api/employees/1/salaries'
const CHANGE = 'POST /api/employees/1/salaries'

function record(amount: string, effective_on: string, status: string, changes = {}) {
  return {
    id: Number(effective_on.replaceAll('-', '')),
    salary: { amount, currency: 'EUR' },
    effective_on,
    reason: 'Yearly review',
    created_by: 'hr.manager@acme.example',
    created_at: '2026-01-05T09:00:00Z',
    status,
    ...changes,
  }
}

const historyOf = (...items: object[]) => Response.json({ items })
const table = () => screen.findByRole('table', { name: 'Salary history' })
const TYPED = { 'New salary': '90000.10', 'Start date': '2026-01-05', Reason: 'Promotion' }

async function openForm(values: Record<string, string> = TYPED) {
  await screen.findByRole('heading', { name: 'Ana Lang' })
  click('Change salary')
  await screen.findByLabelText(/^New salary/)
  type(values)
}

function expectTypedValuesKept() {
  for (const [label, value] of Object.entries(TYPED)) expect(field(label)).toHaveValue(value)
}

/** An answer that arrives only after `release()`. */
function hold(answer: () => Response) {
  let release = () => {}
  const held = new Promise<void>((resolve) => (release = resolve))
  return { answer: () => held.then(answer), release: () => release() }
}

const wait = (ms: number) => act(() => new Promise((resolve) => setTimeout(resolve, ms)))

test('the history says who entered each salary and what became of it', async () => {
  open('/employees/1', {
    [HISTORY]: () =>
      historyOf(
        record('95000.00', '2099-01-01', 'planned', { reason: 'Promotion' }),
        record('85000.00', '2025-01-01', 'current'),
        record('58000.00', '2024-06-01', 'replaced'),
        record('80000.50', '2024-03-01', 'past', { created_by: null }),
      ),
  })

  const [header, ...rows] = within(await table()).getAllByRole('row')

  const columns = within(header).getAllByRole('columnheader')
  expect(columns.map(({ textContent }) => textContent)).toEqual([
    'Amount',
    'Start date',
    'Status', // before the longer texts, so that it is in view on a phone
    'Reason',
    'Entered by',
  ])
  expect(rows).toHaveLength(4)
  const [planned, current, replaced, past] = rows
  expect(planned).toHaveTextContent(/EUR\s95,000\.00.*1 Jan 2099.*Promotion.*hr\.manager@acme\.example/)
  expect(planned).toHaveTextContent(/not in force yet/i)
  expect(current).toHaveTextContent(/85,000\.00.*current/i)
  expect(replaced).toHaveTextContent(/58,000\.00.*corrected/i)
  expect(past).toHaveTextContent(/80,000\.50.*past.*Imported/i)
  for (const row of [current, replaced, past]) expect(row).not.toHaveTextContent(/not in force yet/i)
})

test('someone who has left keeps their history but cannot be given a change', async () => {
  open('/employees/1', {
    'GET /api/employees/1': () => Response.json({ ...ANA, deactivated_on: '2025-06-30' }),
    [HISTORY]: () =>
      historyOf(
        record('95000.00', '2025-07-01', 'not_applied'),
        record('85000.00', '2025-01-01', 'current'),
      ),
  })

  expect(await table()).toHaveTextContent(/95,000\.00.*not applied/i)
  expect(await table()).toHaveTextContent(/85,000\.00.*Last salary/) // and not "Current"
  expect(screen.queryByRole('button', { name: 'Change salary' })).not.toBeInTheDocument()
})

test('a history that fails to load can be tried again, beside the employee', async () => {
  const first = hold(() => new Response('{}', { status: 500 }))
  let answer: () => Response | Promise<Response> = first.answer
  open('/employees/1', { [HISTORY]: () => answer() })
  expect(await screen.findByRole('heading', { name: 'Ana Lang' })).toBeInTheDocument()
  expect(screen.getByRole('progressbar', { name: 'Loading salary history' })).toBeInTheDocument()

  first.release()
  expect(await screen.findByRole('alert')).toHaveTextContent('salary history could not be loaded')
  expect(screen.getByRole('heading', { name: 'Ana Lang' })).toBeInTheDocument()

  answer = () => historyOf(record('85000.00', '2025-01-01', 'current'))
  click('Try again')

  // The button is about to go, and would take the keyboard focus with it.
  expect(screen.getByRole('heading', { name: 'Salary history' })).toHaveFocus()
  expect(await table()).toHaveTextContent('85,000.00')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('an empty history says so', async () => {
  open('/employees/1', { [HISTORY]: () => historyOf() })

  expect(await screen.findByText(/no salary records/i)).toBeInTheDocument()
})

test('a change sends what was typed, and every place shows the new salary', async () => {
  let salary = { amount: '85000.00', currency: 'EUR' }
  let items = [record('85000.00', '2025-01-01', 'current')]
  const changes = open('/', {
    'GET /api/employees': () => pageOf([person('Ana Lang', { salary })]),
    'GET /api/employees/1': async () => {
      // Slow enough to see what the page shows between saving and loading again.
      await new Promise((resolve) => setTimeout(resolve, 20))
      return Response.json({ ...ANA, salary })
    },
    [HISTORY]: () => historyOf(...items),
    [CHANGE]: () => {
      // Its id is also Ana's: the answer is a salary record and not an employee.
      const added = record('90000.10', '2026-01-05', 'current', { id: 1, reason: 'Promotion' })
      items = [added, { ...items[0], status: 'past' }]
      salary = added.salary
      return Response.json(added, { status: 201 })
    },
  })
  fireEvent.click(await screen.findByRole('link', { name: 'Ana Lang' }))
  await table()
  await openForm()
  expect(screen.getByLabelText(/^New salary \(EUR\)/)).toBeInTheDocument()
  const form = screen.queryByRole('dialog') ?? screen.getByRole('main')
  expect(form).toHaveTextContent(/current salary.*EUR\s85,000\.00/i)
  expect(field('Start date')).toHaveAccessibleDescription(/UTC/)

  click('Save change')

  expect(await screen.findByText('Salary change saved.')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Ana Lang' })).toHaveFocus()
  expect(screen.queryByLabelText(/^New salary/)).not.toBeInTheDocument()
  await vi.waitFor(() =>
    expect(screen.getByText('Current salary').parentElement).toHaveTextContent('90,000.10'),
  )
  await vi.waitFor(async () => expect(within(await table()).getAllByRole('row')).toHaveLength(3))
  expect(await table()).toHaveTextContent(/90,000\.10.*current.*85,000\.00.*past/i)
  expect(await table()).toHaveTextContent(/90,000\.10.*Promotion.*85,000\.00/i)
  expect(changes).toEqual([
    {
      request: CHANGE,
      body: { amount: '90000.10', effective_on: '2026-01-05', reason: 'Promotion' },
    },
  ])

  fireEvent.click(screen.getByRole('link', { name: 'Back to employees' }))

  expect(screen.queryByText(/85,000\.00/)).not.toBeInTheDocument()
  expect(await screen.findByText(/90,000\.10/)).toBeInTheDocument()
})

test('errors appear beside their fields, the first gets the focus, and values stay', async () => {
  const changes = open('/employees/1', {
    [CHANGE]: () => invalid({ reason: 'Too long', effective_on: 'Before the hire date' }),
  })
  await openForm({})

  click('Save change')
  for (const label of Object.keys(TYPED)) {
    expect(field(label)).toHaveAccessibleDescription('Fill in this field')
  }
  expect(field('New salary')).toHaveFocus()
  expect(changes).toEqual([])

  type(TYPED)
  click('Save change')
  await vi.waitFor(() => expect(field('Start date')).toHaveFocus())
  expect(field('Start date')).toHaveAccessibleDescription('Before the hire date')
  expect(field('Reason')).toHaveAccessibleDescription('Too long')
  expect(field('New salary')).toBeValid()
  expectTypedValuesKept()
})

test('a change refused because the person has just left says why', async () => {
  open('/employees/1', {
    [CHANGE]: () => Response.json({ detail: 'This person has already left' }, { status: 409 }),
  })
  await openForm()

  click('Save change')

  expect(await screen.findByText('This person has already left')).toBeInTheDocument()
  expectTypedValuesKept()
})

test('while a change is being saved it cannot be sent twice or cancelled', async () => {
  const save = hold(() => new Response('{}', { status: 500 }))
  const changes = open('/employees/1', { [CHANGE]: save.answer })
  await openForm()
  const button = screen.getByRole('button', { name: 'Save change' })

  press(button)
  press(button) // at once, before the page has been drawn again
  await wait(20)
  press(button)
  fireEvent.keyDown(button, { key: 'Escape' })
  click('Cancel')
  await wait(300) // the closing animation, if the form is a dialog

  expectTypedValuesKept()
  save.release()
  expect(await screen.findByRole('alert')).toHaveTextContent('could not be saved')
  expectTypedValuesKept()
  expect(changes).toHaveLength(1)

  click('Cancel') // now it works
  await vi.waitFor(() => expect(screen.queryByLabelText(/^New salary/)).not.toBeInTheDocument())
})

test('a list opened with Back while a change is being saved shows the new salary', async () => {
  let salary = { amount: '85000.00', currency: 'EUR' }
  const save = hold(() => {
    salary = { amount: '90000.10', currency: 'EUR' }
    return Response.json(record('90000.10', '2026-01-05', 'current'), { status: 201 })
  })
  open('/', {
    'GET /api/employees': () => pageOf([person('Ana Lang', { salary })]),
    [CHANGE]: save.answer,
  })
  fireEvent.click(await screen.findByRole('link', { name: 'Ana Lang' }))
  await openForm()
  click('Save change')

  act(() => window.history.back())
  await screen.findByRole('heading', { name: 'Employees' })
  await wait(20) // the list has now been loaded again, too early
  expect(screen.getByText(/85,000\.00/)).toBeInTheDocument()
  save.release()

  expect(await screen.findByText(/90,000\.10/)).toBeInTheDocument()
  expect(screen.queryByText(/85,000\.00/)).not.toBeInTheDocument()
})

test('a saved change whose new details fail to load warns that they may be old', async () => {
  let ana: () => Response = () => Response.json(ANA)
  open('/employees/1', {
    'GET /api/employees/1': () => ana(),
    [CHANGE]: () => {
      ana = () => new Response('{}', { status: 500 })
      return Response.json(record('90000.10', '2026-01-05', 'current'), { status: 201 })
    },
  })
  await openForm()
  click('Save change')

  expect(await screen.findByText('Salary change saved.')).toBeInTheDocument()
  expect(screen.getByRole('alert')).toHaveTextContent('may be out of date')

  ana = () => Response.json({ ...ANA, salary: { amount: '90000.10', currency: 'EUR' } })
  click('Try again')

  expect(screen.getByRole('heading', { name: 'Ana Lang' })).toHaveFocus()
  expect(await screen.findByText(/90,000\.10/)).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('a history still loading when a change is saved does not hide that change', async () => {
  const first = hold(() => historyOf(record('85000.00', '2025-01-01', 'current')))
  const saved = record('90000.10', '2026-01-05', 'current')
  let changed = false
  open('/employees/1', {
    [HISTORY]: () => (changed ? historyOf(saved) : first.answer()),
    [CHANGE]: () => {
      changed = true
      return Response.json(saved, { status: 201 })
    },
  })
  await openForm()

  click('Save change')
  await wait(50)
  first.release()

  expect(await table()).toHaveTextContent('90,000.10')
})

test('details that fail to load again do not close an open form', async () => {
  let ana = () => Response.json(ANA)
  open('/employees/1', { 'GET /api/employees/1': () => ana() })
  await openForm()

  ana = () => new Response('{}', { status: 500 })
  fireEvent(window, new Event('visibilitychange')) // coming back to the tab loads it again

  expect(await screen.findByText(/may be out of date/)).toBeInTheDocument()
  expectTypedValuesKept()
})

test('a change refused because the person has left also updates the page behind it', async () => {
  let ana: object = ANA
  open('/employees/1', {
    'GET /api/employees/1': () => Response.json(ana),
    [CHANGE]: () => {
      ana = { ...ANA, deactivated_on: '2025-06-30' }
      return Response.json({ detail: 'This person has already left' }, { status: 409 })
    },
  })
  await openForm()
  click('Save change')

  expect(await screen.findByText('30 Jun 2025')).toBeInTheDocument()
  expect(field('Start date')).toHaveAccessibleDescription('This person has already left')
  expectTypedValuesKept()

  click('Cancel')

  expect(await screen.findByRole('heading', { name: 'Ana Lang' })).toHaveFocus()
  expect(screen.queryByRole('button', { name: 'Change salary' })).not.toBeInTheDocument()
})

test('Escape returns to the button, also after an earlier change', async () => {
  open('/employees/1', {
    [CHANGE]: () => Response.json(record('90000.10', '2026-01-05', 'current'), { status: 201 }),
  })
  await openForm()
  click('Save change')
  await screen.findByText('Salary change saved.')

  click('Change salary')
  fireEvent.keyDown(await screen.findByRole('dialog'), { key: 'Escape' })

  expect(await screen.findByRole('button', { name: 'Change salary' })).toHaveFocus()
})
