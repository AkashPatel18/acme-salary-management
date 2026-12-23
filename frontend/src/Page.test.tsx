import { act, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { open } from './test-app'

test.each([{ from: 5 }, { from: {} }, { from: '//elsewhere.example' }])(
  'the way back ignores a search that is not one: $from',
  async (state) => {
    open('/employees/1', {})
    await screen.findByRole('heading', { name: 'Ana Lang' })

    // The browser keeps this state with the address, even after an update of the app.
    act(() => {
      window.history.replaceState({ usr: state }, '')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })

    expect(screen.getByRole('link', { name: 'Back to employees' })).toHaveAttribute('href', '/')
  },
)
