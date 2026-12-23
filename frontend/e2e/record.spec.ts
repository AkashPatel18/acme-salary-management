import { expect, test } from '@playwright/test'

const EMAIL = process.env.DEMO_EMAIL ?? 'hr.manager@acme.example'
const PASSWORD = process.env.DEMO_PASSWORD ?? 'local-only-password'

// Every run leaves one more invented person in the database, because the app never
// deletes anyone. That is fine locally and in CI, but must never reach the live site.
test.skip(
  ({ baseURL }) => !['localhost', '127.0.0.1'].includes(new URL(baseURL!).hostname),
  'This adds a person, so it only runs against localhost',
)

test('the HR Manager adds, edits, pays and deactivates someone, then finds them', async ({ page }) => {
  const code = `T${Date.now()}`
  // The app counts days in UTC. Read once: if midnight passes during the test, the raise
  // is from yesterday and still current, and the planned change is still weeks away.
  const now = new Date()
  const today = now.toISOString().slice(0, 10)
  const nextMonth = new Date(now.getTime() + 30 * 86_400_000).toISOString().slice(0, 10)
  await page.goto('/')
  await page.getByLabel('Email').fill(EMAIL)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()

  await page.setViewportSize({ width: 360, height: 740 }) // a phone
  const pageWidth = () => page.evaluate(() => document.documentElement.scrollWidth)
  await page.getByLabel('Status').selectOption('Inactive')
  const currentSalary = page.getByText('Current salary', { exact: true }).locator('..')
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
  await expect(currentSalary).toContainText(/JPY\s5,400,000/)
  expect(await pageWidth()).toBe(360)

  await page.getByRole('button', { name: 'Edit' }).click()
  await page.getByLabel('Full name').fill('Robin Sample')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByRole('heading', { name: 'Robin Sample' })).toBeFocused()

  const dialog = page.getByRole('dialog')
  /** How far any status is cut off on the right by the box that the table scrolls in. */
  const statusCutOff = () =>
    page.getByRole('region', { name: 'Salary history table' }).evaluate((box) => {
      const edges = [...box.querySelectorAll('td:nth-child(3)')].map(
        (cell) => cell.getBoundingClientRect().right,
      )
      return Math.max(0, Math.max(...edges) - box.getBoundingClientRect().right)
    })
  const entry = (reason: string) => page.getByRole('row').filter({ hasText: reason })
  async function changeSalary(amount: string, date: string, reason: string) {
    await page.getByRole('button', { name: 'Change salary' }).click()
    await dialog.getByLabel('New salary (JPY)').fill(amount)
    await dialog.getByLabel('Start date').fill(date)
    await dialog.getByLabel('Reason').fill(reason)
    await dialog.getByRole('button', { name: 'Save change' }).click()
    await expect(page.getByText('Salary change saved.')).toBeVisible()
    await expect(dialog).toBeHidden()
  }

  await changeSalary('6000000', today, 'Yearly raise')
  await expect(currentSalary).toContainText(/JPY\s6,000,000/)
  await expect(entry('Yearly raise')).toContainText(/JPY\s6,000,000/)
  await expect(entry('Yearly raise').getByRole('cell', { name: 'Current' })).toBeVisible()
  await expect(entry('Yearly raise').getByRole('cell', { name: EMAIL })).toBeVisible()

  await changeSalary('7000000', nextMonth, 'Promotion')
  await expect(entry('Promotion')).toContainText('Planned, not in force yet')
  await expect(currentSalary).toContainText(/JPY\s6,000,000/)

  await changeSalary('6100000', today, 'Typing mistake')
  await expect(currentSalary).toContainText(/JPY\s6,100,000/)
  await expect(entry('Typing mistake').getByRole('cell', { name: 'Current' })).toBeVisible()
  await expect(entry('Yearly raise')).toContainText(/JPY\s6,000,000/)
  await expect(entry('Yearly raise')).toContainText('Corrected by a later entry')
  expect(await pageWidth()).toBe(360)
  expect(await statusCutOff()).toBe(0)

  await page.getByRole('link', { name: 'Back to employees' }).click()
  await expect(page.getByLabel('Status')).toHaveValue('inactive')
  await page.getByLabel('Status').selectOption('All')
  await page.getByLabel('Search by name or code').fill(code)
  await expect(page.getByRole('row').nth(1)).toContainText(/JPY\s6,100,000/)
  await page.getByRole('link', { name: 'Robin Sample' }).click()

  await page.getByRole('button', { name: 'Deactivate' }).click()
  await dialog.getByLabel('Leaving date').fill('2025-06-30')
  await dialog.getByRole('button', { name: 'Deactivate' }).click()
  await expect(page.getByText('Robin Sample was deactivated.')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Robin Sample' })).toBeFocused()
  await expect(page.getByRole('button', { name: 'Change salary' })).toBeHidden()
  await expect(entry('Promotion')).toContainText('Not applied, starts after the leaving date')
  expect(await statusCutOff()).toBe(0)

  await page.getByRole('link', { name: 'Back to employees' }).click()
  await expect(page.getByLabel('Status')).toHaveValue('all')
  await expect(page.getByLabel('Search by name or code')).toHaveValue(code)
  await expect(page.getByRole('row').nth(1)).toContainText('Robin Sample')
  await expect(page.getByText('Left 30 Jun 2025')).toBeVisible()
})
