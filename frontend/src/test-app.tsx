import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { vi } from 'vitest'
import App from './App'
import { person, REFERENCE } from './test-data'

export const ANA = person('Ana Lang', { department_id: 2, title_id: 3 })

type Answers = Record<string, () => Response | Promise<Response>>

/** Opens the app, signed in. `answers` maps requests, such as "GET /api/employees/1". */
export function open(url: string, answers: Answers) {
  window.history.replaceState(null, '', url)
  const changes: { request: string; body: unknown }[] = []
  const all: Answers = {
    'GET /api/auth/me': () => Response.json({ email: 'hr.manager@acme.example' }),
    'GET /api/reference': () => Response.json(REFERENCE),
    'GET /api/employees/1': () => Response.json(ANA),
    ...answers,
  }
  // Tests about something else need not know that the page also asks for the history.
  const noHistory = /^GET \/api\/employees\/\w+\/salaries$/
  vi.stubGlobal('fetch', async (path: string, init: RequestInit = {}) => {
    const request = `${init.method ?? 'GET'} ${path.split('?')[0]}`
    if (!all[request] && noHistory.test(request)) return Response.json({ items: [] })
    if (!all[request]) throw new Error(`Unexpected request: ${request}`)
    if (init.method) {
      const isCsv = new Headers(init.headers).get('Content-Type') === 'text/csv'
      changes.push({ request, body: isCsv ? init.body : JSON.parse(String(init.body)) })
    }
    return all[request]()
  })
  renderApp()
  return changes
}

export function renderApp() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <App />
    </QueryClientProvider>,
  )
}

export function invalid(messages: Record<string, string>) {
  const detail = Object.entries(messages).map(([field, msg]) => ({
    type: 'value_error',
    loc: ['body', field],
    msg,
  }))
  return Response.json({ detail }, { status: 422 })
}

export const field = (label: string) => screen.getByLabelText(new RegExp(`^${label}`))

/** Clicking a button also moves the focus to it in a browser, but not in jsdom. */
export function press(button: HTMLElement) {
  button.focus()
  fireEvent.click(button)
}

export const click = (name: string) => press(screen.getByRole('button', { name }))

export function type(values: Record<string, string>) {
  for (const [label, value] of Object.entries(values)) {
    fireEvent.change(field(label), { target: { value } })
  }
}
