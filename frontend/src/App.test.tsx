import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act as reactAct, fireEvent, render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import App from './App'

const EMAIL = 'hr.manager@acme.example'
const PASSWORD = 'correct-horse-battery'

/** Renders the app against a small stand-in for the API that remembers the session. */
function renderApp({ signedIn = false, refuseLoginWith = 401 } = {}) {
  const queryClient = new QueryClient()
  // While `hold` is set, new requests are handled but their answers wait for it.
  const api = { signedIn, queryClient, hold: undefined as Promise<void> | undefined }

  async function answer(path: string, init: RequestInit = {}): Promise<Response> {
    switch (`${init.method ?? 'GET'} ${path}`) {
      case 'GET /api/employees?':
        return api.signedIn
          ? Response.json({ items: [], total: 0, page: 1, page_size: 25 })
          : Response.json({ detail: 'Not signed in' }, { status: 401 })
      case 'GET /api/reference':
        return Response.json({ countries: [], departments: [], titles: [], currencies: [] })
      case 'GET /api/auth/me':
        return api.signedIn
          ? Response.json({ email: EMAIL })
          : Response.json({ detail: 'Not signed in' }, { status: 401 })
      case 'POST /api/auth/login': {
        const isJson = new Headers(init.headers).get('content-type') === 'application/json'
        const { email, password } = JSON.parse(String(init.body))
        if (!isJson) return Response.json({ detail: [] }, { status: 422 })
        api.signedIn = email === EMAIL && password === PASSWORD
        return api.signedIn
          ? Response.json({ email: EMAIL })
          : Response.json({ detail: 'Refused' }, { status: refuseLoginWith })
      }
      case 'POST /api/auth/logout':
        if (!api.signedIn) return Response.json({ detail: 'Not signed in' }, { status: 401 })
        api.signedIn = false
        return new Response(null, { status: 204 })
      default:
        throw new Error(`Unexpected request: ${init.method} ${path}`)
    }
  }

  async function answerWhenReleased(path: string, init?: RequestInit) {
    const { hold } = api
    const response = await answer(path, init)
    await hold
    return response
  }

  vi.stubGlobal('fetch', vi.fn(answerWhenReleased))
  render(
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>,
  )
  return api
}

/** A promise that the test resolves when it wants to. */
function pause() {
  let release = () => {}
  const paused = new Promise<void>((resolve) => (release = resolve))
  return { paused, release }
}

async function submitLogin(password: string) {
  fireEvent.change(await screen.findByLabelText(/^Email/), { target: { value: EMAIL } })
  fireEvent.change(screen.getByLabelText(/^Password/), { target: { value: password } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
}

async function expectLoginForm() {
  expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument()
  expect(screen.getByLabelText(/^Email/)).toBeInTheDocument()
  expect(screen.getByLabelText(/^Password/)).toHaveAttribute('type', 'password')
  expect(screen.queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument()
  expect(screen.queryByText(EMAIL)).not.toBeInTheDocument()
}

test('a visitor who is not signed in sees the login form', async () => {
  renderApp()

  await expectLoginForm()
})

test('signing in replaces the form with the app and shows who is signed in', async () => {
  renderApp()

  await submitLogin(PASSWORD)

  expect(await screen.findByRole('button', { name: 'Sign out' })).toBeInTheDocument()
  expect(screen.getByText(EMAIL)).toBeInTheDocument()
  expect(screen.queryByLabelText(/^Password/)).not.toBeInTheDocument()
})

test.each([
  { status: 401, message: 'Email or password is incorrect.' },
  { status: 429, message: 'Too many attempts. Try again in a minute.' },
])('a login refused with $status explains why', async ({ status, message }) => {
  renderApp({ refuseLoginWith: status })

  await submitLogin('wrong')

  expect(await screen.findByRole('alert')).toHaveTextContent(message)
  await expectLoginForm()
})

test('signing out returns to the login form', async () => {
  const api = renderApp({ signedIn: true })

  fireEvent.click(await screen.findByRole('button', { name: 'Sign out' }))

  await expectLoginForm()
  expect(api.signedIn).toBe(false)
})

test.each([
  {
    action: 'coming back to the tab',
    act: () => window.dispatchEvent(new Event('visibilitychange')),
  },
  {
    action: 'signing out',
    act: () => fireEvent.click(screen.getByRole('button', { name: 'Sign out' })),
  },
])('$action after the session has ended returns to the login form', async ({ act }) => {
  const api = renderApp({ signedIn: true })
  await screen.findByRole('button', { name: 'Sign out' })

  api.signedIn = false
  act()

  await expectLoginForm()
})

test('signing out forgets the data that was loaded', async () => {
  const { queryClient } = renderApp({ signedIn: true })
  await screen.findByRole('button', { name: 'Sign out' })
  queryClient.setQueryData(['employees'], ['someone'])

  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))

  await expectLoginForm()
  expect(queryClient.getQueryData(['employees'])).toBeUndefined()
})

test('a late answer about who is signed in does not undo signing out', async () => {
  const api = renderApp({ signedIn: true })
  await screen.findByRole('button', { name: 'Sign out' })
  const late = pause()
  api.hold = late.paused
  vi.mocked(fetch).mockClear()
  window.dispatchEvent(new Event('visibilitychange'))
  await vi.waitFor(() => expect(fetch).toHaveBeenCalledWith('/api/auth/me', expect.anything()))
  api.hold = undefined

  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))
  await expectLoginForm()
  await reactAct(async () => {
    late.release()
    await new Promise((resolve) => setTimeout(resolve, 20))
  })

  await expectLoginForm()
})

test('a second click while signing in sends nothing and keeps the focus', async () => {
  const api = renderApp()
  await screen.findByRole('button', { name: 'Sign in' })
  const reply = pause()
  api.hold = reply.paused
  const button = screen.getByRole('button', { name: 'Sign in' })
  button.focus()
  await submitLogin('wrong')
  await reactAct(() => new Promise((resolve) => setTimeout(resolve, 20)))

  // A disabled button loses the focus in browsers, though not in jsdom.
  expect(button).toBeEnabled()
  fireEvent.click(button)
  reply.release()

  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(button).toHaveFocus()
  const logins = vi.mocked(fetch).mock.calls.filter(([path]) => path === '/api/auth/login')
  expect(logins).toHaveLength(1)
})
