import { expect, test } from '@playwright/test'

const EMAIL = process.env.DEMO_EMAIL ?? 'hr.manager@acme.example'
const PASSWORD = process.env.DEMO_PASSWORD ?? 'local-only-password'

// Every run leaves one more invented person in the database, because the app never
// deletes anyone. That is fine locally and in CI, but must never reach the live site.
test.skip(
  ({ baseURL }) => !['localhost', '127.0.0.1'].includes(new URL(baseURL!).hostname),
  'This adds a person, so it only runs against localhost',
)

test('the HR Manager adds, edits and deactivates someone, then finds them', async ({ page }) => {
  const code = `T${Date.now()}`
  await page.goto('/')
  await page.getByLabel('Email').fill(EMAIL)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()

  await page.setViewportSize({ width: 360, height: 740 }) // a phone
  const pageWidth = () => page.evaluate(() => document.documentElement.scrollWidth)
  await page.getByLabel('Status').selectOption('Inactive')
  await page.getByRole('link', { name: 'Add employee' }).click()
  await page.getByLabel('Employee code').fill(code.toLowerCase())
  await page.getByLabel('Full name').fill('Robin Example')
  await page.getByLabel('Country').selectOption('Japan')
  await page.getByLabel('Department').selectOption('Finance')
  await page.getByLabel('Job title').selectOption('Accountant')
  await page.getByLabel('Hire date').fill('2024-04-01')
  const salary = page.getByLabel('Annual gross salary (JPY)')
  await salary.fill('5400000.5')
  await page.getByRole('button', { name: 'Add employee' }).click()
  await expect(salary).toBeFocused()
  await expect(salary).toHaveAccessibleDescription('This currency has no decimal places')
  expect(await pageWidth()).toBe(360)
  await salary.fill('5400000')
  await salary.press('Enter')
  await expect(page.getByText('Robin Example was added.')).toBeVisible()
  await expect(page.getByText(/JPY\s5,400,000/)).toBeVisible()
  expect(await pageWidth()).toBe(360)

  await page.getByRole('button', { name: 'Edit' }).click()
  await page.getByLabel('Full name').fill('Robin Sample')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByRole('heading', { name: 'Robin Sample' })).toBeFocused()

  await page.getByRole('button', { name: 'Deactivate' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Leaving date').fill('2025-06-30')
  await dialog.getByRole('button', { name: 'Deactivate' }).click()
  await expect(page.getByText('Robin Sample was deactivated.')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Robin Sample' })).toBeFocused()

  await page.getByRole('link', { name: 'Back to employees' }).click()
  await expect(page.getByLabel('Status')).toHaveValue('inactive')
  await page.getByLabel('Search by name or code').fill(code)
  await expect(page.getByRole('row').nth(1)).toContainText('Robin Sample')
  await expect(page.getByText('Left 30 Jun 2025')).toBeVisible()
})
