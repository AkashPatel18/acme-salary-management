import { expect, test } from '@playwright/test'

const EMAIL = process.env.DEMO_EMAIL ?? 'hr.manager@acme.example'
// The throwaway from .env.example. Set DEMO_PASSWORD for any other environment.
const PASSWORD = process.env.DEMO_PASSWORD ?? 'local-only-password'

test('the HR Manager signs in, stays signed in after a refresh, and signs out', async ({ page }) => {
  const email = page.getByLabel('Email')
  const password = page.getByLabel('Password')
  const signIn = page.getByRole('button', { name: 'Sign in' })
  const signOut = page.getByRole('button', { name: 'Sign out' })

  await page.goto('/')
  await email.fill(EMAIL)
  // One failure per run, cleared by the login below: five in a minute lock the account.
  await password.fill(`not-${PASSWORD}`)
  await signIn.click()
  await expect(page.getByRole('alert')).toHaveText('Email or password is incorrect.')

  await password.fill(PASSWORD)
  await signIn.click()
  await expect(signOut).toBeVisible()
  await expect(page.getByText(EMAIL)).toBeVisible()
  const desktop = page.viewportSize()!
  await page.setViewportSize({ width: 360, height: 740 }) // a phone
  await expect(signOut).toBeInViewport({ ratio: 1 })
  await page.setViewportSize(desktop)

  await page.reload()
  await expect(signOut).toBeVisible()

  await signOut.click()
  await expect(signIn).toBeVisible()

  await page.reload()
  await expect(signIn).toBeVisible()
  await expect(signOut).toBeHidden()
})
