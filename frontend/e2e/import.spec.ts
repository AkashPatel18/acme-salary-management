import { expect, test } from '@playwright/test'

const EMAIL = process.env.DEMO_EMAIL ?? 'hr.manager@acme.example'
const PASSWORD = process.env.DEMO_PASSWORD ?? 'local-only-password'

// Every run leaves one more invented person in the database, as in record.spec.ts.
test.skip(
  ({ baseURL }) => !['localhost', '127.0.0.1'].includes(new URL(baseURL!).hostname),
  'This adds a person, so it only runs against localhost',
)

test('the HR Manager imports a file from Excel, then finds the new person', async ({ page }) => {
  const code = `C${Date.now()}`
  const file = [
    '\ufeffcode;name;country;department;title;hired_on;salary',
    `${code};Kim Example;JP;finance;accountant;2024-04-01;5400000`,
    `${code};Kim Again;JP;finance;accountant;2024-04-01;5400000.5`,
  ].join('\r\n')
  await page.setViewportSize({ width: 390, height: 740 }) // a phone
  const pageWidth = () => page.evaluate(() => document.documentElement.scrollWidth)
  await page.goto('/')
  await page.getByLabel('Email').fill(EMAIL)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByRole('link', { name: 'Import CSV' }).click()

  // The file picker opens from the keyboard.
  const picker = page.waitForEvent('filechooser')
  await page.getByRole('button', { name: 'Choose a CSV file' }).press('Enter')
  await (await picker).setFiles({ name: 'new.csv', mimeType: 'text/csv', buffer: Buffer.from(file) })

  await expect(page.getByText('1 can be added, 1 has problems')).toBeVisible()
  await expect(page.getByRole('row').filter({ hasText: 'on line 2' })).toContainText(
    /3.*This currency has no decimal places/,
  )
  await expect(page.getByRole('row').filter({ hasText: 'Kim Example' })).toContainText(/JPY\s5,400,000/)
  expect(await pageWidth()).toBe(390)
  await page.getByRole('button', { name: 'Add 1 employee' }).click()
  await expect(page.getByText('1 employee was added.')).toBeVisible()

  await page.getByRole('link', { name: 'Back to employees' }).click()
  await page.getByLabel('Search by name or code').fill(code)
  await expect(page.getByRole('row').nth(1)).toContainText(/Kim Example.*JPY\s5,400,000/)
})
