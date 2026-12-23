import { expect, test } from '@playwright/test'

const EMAIL = process.env.DEMO_EMAIL ?? 'hr.manager@acme.example'
const PASSWORD = process.env.DEMO_PASSWORD ?? 'local-only-password'

test('the HR Manager finds people, and a refresh keeps the search', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Email').fill(EMAIL)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Employees' })).toBeFocused()

  const firstRow = page.getByRole('row').nth(1)
  await page.getByLabel('Search by name or code').fill('ivan tan')
  await expect(firstRow).toContainText('Ivan Tan')
  await page.getByLabel('Country').selectOption('Germany')
  await page.getByLabel('Status').selectOption('All')
  await page.getByRole('button', { name: 'Salary' }).click()
  await page.getByRole('button', { name: 'Salary' }).click()

  async function expectResults() {
    await expect(page).toHaveURL('/?q=ivan+tan&country=DE&status=all&sort=-salary')
    await expect(page.getByLabel('Search by name or code')).toHaveValue('ivan tan')
    await expect(page.getByLabel('Country')).toHaveValue('DE')
    await expect(page.getByRole('columnheader', { name: 'Salary' })).toHaveAttribute(
      'aria-sort',
      'descending',
    )
    await expect(firstRow).toContainText('Ivan Tan')
    await expect(firstRow).toContainText(/E\d{5}/)
    await expect(firstRow).toContainText(/EUR\s[\d,]+\.\d\d/)
  }
  await expectResults()
  await page.reload()
  await expectResults()

  await page.setViewportSize({ width: 390, height: 740 })
  await expect(firstRow.getByRole('cell', { name: /EUR/ })).toBeInViewport({ ratio: 1 })
  await page.setViewportSize({ width: 360, height: 740 }) // a phone
  const pageWidth = () => page.evaluate(() => document.documentElement.scrollWidth)
  expect(await pageWidth()).toBe(360)
})
