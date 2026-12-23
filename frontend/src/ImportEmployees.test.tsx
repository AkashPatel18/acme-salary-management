import { act, fireEvent, screen, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { click, invalid, open, press } from './test-app'
import { pageOf, person } from './test-data'

const PREVIEW = 'POST /api/employees/import/preview'
const IMPORT = 'POST /api/employees/import'

function row(number: number) {
  return {
    line: number + 1,
    code: `N${number}`,
    name: `Person ${number}`,
    country: 'DE',
    department: 'Engineering',
    title: 'Lead Engineer',
    hired_on: '2024-03-01',
    salary: { amount: '85000.10', currency: 'EUR' },
  }
}

const rows = (count: number) => Array.from({ length: count }, (_, index) => row(index + 1))
const PROBLEM = { line: 7, code: 'N9', errors: { salary: 'Enter an amount above 0', row: 'Too short' } }
const preview = (valid: object[], problems: object[] = []) =>
  Response.json({ valid, invalid: problems })

function choose(content: BlobPart, name = 'people.csv') {
  const file = new File([content], name)
  fireEvent.change(screen.getByLabelText('CSV file'), { target: { files: [file] } })
  return file
}

/** An answer that arrives when the test says so. */
function later() {
  let send: (response: Response) => void = () => {}
  const answer = new Promise<Response>((resolve) => (send = resolve))
  return { answer, send: (response: Response) => act(async () => send(response)) }
}

test('the list leads to the import, which explains the file and offers a template', async () => {
  open('/?country=DE', { 'GET /api/employees': () => pageOf([person('Ana Lang')]) })

  fireEvent.click(await screen.findByRole('link', { name: 'Import CSV' }))

  expect(await screen.findByRole('heading', { name: 'Import employees' })).toHaveFocus()
  expect(window.location.pathname).toBe('/employees/import')
  const template = screen.getByRole('link', { name: 'Download a template' })
  expect(template).toHaveAttribute('download')
  const [header, example] = decodeURIComponent(template.getAttribute('href')!)
    .split(/^data:[^,]*,/)[1]
    .split('\r\n')
  expect(header).toBe('code,name,country,department,title,hired_on,salary')
  expect(example.split(',')).toHaveLength(7)
  expect(screen.getByRole('link', { name: 'Back to employees' })).toHaveAttribute(
    'href',
    '/?country=DE',
  )
})

test('a file is checked, and saved once after a double click', async () => {
  const saving = later()
  const sent = open('/employees/import', {
    [PREVIEW]: () => preview(rows(27), [PROBLEM]),
    [IMPORT]: () => saving.answer,
    'GET /api/employees': () => pageOf([person('Ana Lang')]),
  })
  await screen.findByRole('heading', { name: 'Import employees' })

  choose('\ufeffcode,name\r\n')

  expect(await screen.findByText('27 can be added, 1 has problems')).toBeInTheDocument()
  const [problems, valid] = screen.getAllByRole('table')
  expect(within(problems).getAllByRole('row')[1]).toHaveTextContent(
    /7.*N9.*Salary: Enter an amount above 0.*Too short/,
  )
  expect(within(valid).getAllByRole('row')).toHaveLength(28) // the header and everybody
  // The keyboard can scroll the box they are in.
  expect(screen.getByRole('region', { name: 'Employees to add' })).toHaveAttribute('tabindex', '0')
  expect(valid).toHaveTextContent(/N1.*Person 1.*EUR\s85,000\.10/)

  const save = screen.getByRole('button', { name: 'Add 27 employees' })
  press(save)
  press(save)
  expect(await screen.findByRole('progressbar', { name: 'Saving' })).toBeInTheDocument()
  await saving.send(Response.json({ added: 27, invalid: [PROBLEM] }))

  expect(await screen.findByText('27 employees were added.')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Import employees' })).toHaveFocus()
  expect(screen.queryByRole('button', { name: /^Add/ })).not.toBeInTheDocument()
  expect(screen.getByRole('table')).toHaveTextContent('Enter an amount above 0')
  expect(sent.filter(({ request }) => request === IMPORT)).toHaveLength(1)
  expect(sent.map(({ body }) => body)).toEqual(Array(2).fill({ csv: 'code,name\r\n' }))
})

test('without a valid row there is nothing to save', async () => {
  open('/employees/import', { [PREVIEW]: () => preview([], [PROBLEM]) })
  await screen.findByRole('heading', { name: 'Import employees' })

  choose('x')

  expect(await screen.findByText('0 can be added, 1 has problems')).toBeInTheDocument()
  expect(screen.queryByText(/already added can be ignored/)).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Add/ })).not.toBeInTheDocument()
})

test('another file clears the preview at once, and a late answer never shows', async () => {
  const answers = [later(), later(), later()]
  let asked = 0
  open('/employees/import', { [PREVIEW]: () => answers[asked++].answer })
  await screen.findByRole('heading', { name: 'Import employees' })
  choose('first', 'first.csv')
  await vi.waitFor(() => expect(asked).toBe(1))
  await answers[0].send(preview([row(1)]))
  expect(await screen.findByText('Person 1')).toBeInTheDocument()

  choose('second', 'second.csv')
  await vi.waitFor(() => expect(screen.queryByText('Person 1')).not.toBeInTheDocument())
  await vi.waitFor(() => expect(asked).toBe(2))
  expect(screen.queryByRole('button', { name: /^Add/ })).not.toBeInTheDocument()
  choose('third', 'third.csv')
  await vi.waitFor(() => expect(asked).toBe(3))
  await answers[2].send(preview([row(3)]))
  await answers[1].send(preview([row(2)]))

  expect(await screen.findByText('Person 3')).toBeInTheDocument()
  expect(screen.getByText('third.csv')).toBeInTheDocument()
  expect(screen.queryByText('Person 2')).not.toBeInTheDocument()
})

test.each([
  { problem: 'too large', content: 'x'.repeat(300_001), message: 'larger than 300 KB' },
  { problem: 'not UTF-8', content: new Uint8Array([0x4d, 0xfc, 0x6c]), message: 'UTF-8' },
])('a file that is $problem is refused without sending it', async ({ content, message }) => {
  const sent = open('/employees/import', {})
  await screen.findByRole('heading', { name: 'Import employees' })

  choose(content)

  expect(await screen.findByRole('alert')).toHaveTextContent(message)
  expect(sent).toEqual([])
})

test('a file the API cannot read shows its reason', async () => {
  open('/employees/import', { [PREVIEW]: () => invalid({ csv: 'The file is empty' }) })
  await screen.findByRole('heading', { name: 'Import employees' })

  choose('')

  expect(await screen.findByRole('alert')).toHaveTextContent('The file is empty')
})

test('a failed check and a failed save can be tried again, and nothing is lost', async () => {
  let working = false
  const unless = (answer: () => Response) => () =>
    working ? answer() : new Response('{}', { status: 500 })
  open('/employees/import', {
    [PREVIEW]: unless(() => preview([row(1)])),
    [IMPORT]: unless(() => Response.json({ added: 1, invalid: [] })),
  })
  await screen.findByRole('heading', { name: 'Import employees' })
  choose('x')
  expect(await screen.findByRole('alert')).toHaveTextContent('could not be checked')
  working = true
  click('Try again')
  expect(await screen.findByText('Person 1')).toBeInTheDocument()

  working = false
  click('Add 1 employee')
  expect(await screen.findByRole('alert')).toHaveTextContent('could not be saved')
  expect(screen.getByText('Person 1')).toBeInTheDocument()
  working = true
  click('Try again')

  expect(await screen.findByText('1 employee was added.')).toBeInTheDocument()
})

test('a code taken meanwhile says that nothing was saved, and checks the file again', async () => {
  let taken = false
  open('/employees/import', {
    [PREVIEW]: () =>
      taken
        ? preview([], [{ line: 2, code: 'N1', errors: { code: 'This code is already used' } }])
        : preview([row(1)]),
    [IMPORT]: () => {
      taken = true
      return Response.json({ detail: 'A code was taken' }, { status: 409 })
    },
  })
  await screen.findByRole('heading', { name: 'Import employees' })
  choose('x')
  press(await screen.findByRole('button', { name: 'Add 1 employee' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Nothing was saved')

  click('Check again')

  expect(await screen.findByText(/This code is already used/)).toBeInTheDocument()
  expect(screen.getByText(/already added can be ignored/)).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('a save without an answer says that it may have worked, and checks the file again', async () => {
  const sent = open('/employees/import', {
    [PREVIEW]: () => preview(rows(1000)),
    [IMPORT]: () => Promise.reject(new TypeError('Failed to fetch')),
  })
  await screen.findByRole('heading', { name: 'Import employees' })
  choose('x')
  expect(await screen.findByText('1,000 can be added, 0 have problems')).toBeInTheDocument()

  click('Add 1,000 employees')
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'No answer arrived, so the employees may have been added.',
  )
  click('Check again')

  await vi.waitFor(() =>
    expect(sent.map(({ request }) => request)).toEqual([PREVIEW, IMPORT, PREVIEW]),
  )
})

test('a file that changed on the disk has to be chosen again', async () => {
  open('/employees/import', { [PREVIEW]: () => new Response('{}', { status: 500 }) })
  await screen.findByRole('heading', { name: 'Import employees' })
  const file = choose('x')
  await screen.findByRole('alert')
  file.arrayBuffer = () => Promise.reject(new DOMException('', 'NotReadableError'))

  click('Try again')

  expect(await screen.findByText(/Choose it again/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
})

test('a save that adds nobody keeps the keyboard focus on the page', async () => {
  const problem = { line: 2, code: 'N1', errors: { code: 'This code is already used' } }
  open('/employees/import', {
    [PREVIEW]: () => preview([row(1)]),
    [IMPORT]: () => Response.json({ added: 0, invalid: [problem] }),
  })
  await screen.findByRole('heading', { name: 'Import employees' })
  choose('x')
  press(await screen.findByRole('button', { name: 'Add 1 employee' }))

  expect(await screen.findByText('1 has problems and was not added')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Import employees' })).toHaveFocus()
})

test('the accepted countries, departments and titles can be opened', async () => {
  open('/employees/import', {})
  const germany = await screen.findByText(/DE \(Germany\)/)
  expect(germany).not.toBeVisible()

  fireEvent.click(screen.getByText('Accepted countries, departments and job titles'))

  for (const text of [/JP \(Japan\)/, /Engineering/, /Lead Engineer/]) {
    expect(screen.getByText(text)).toBeVisible()
  }
  expect(screen.getByText(/Excel may rewrite dates/)).toHaveTextContent('YYYY-MM-DD')
})
