import { expect, test } from '@playwright/test'

const EMAIL = process.env.DEMO_EMAIL ?? 'hr.manager@acme.example'
const PASSWORD = process.env.DEMO_PASSWORD ?? 'local-only-password'

// This changes nothing, so it can run against any environment. Others can change the data
// meanwhile, so it checks what kind of figures there are, never which.
test('the HR Manager explores pay in one country, and returns to it from a person', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Email').fill(EMAIL)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()

  const insights = page.getByRole('link', { name: 'Insights', exact: true })
  const heading = page.getByRole('heading', { name: 'Insights' })
  const totals = page.getByRole('region', { name: 'Totals' })
  const breakdown = page.getByRole('region', { name: 'Pay breakdown', exact: true })
  const distribution = page.getByRole('region', { name: 'Pay distribution' })
  const outliers = page.getByRole('region', { name: 'Outliers', exact: true })
  await insights.click()
  await expect(heading).toBeFocused()
  await expect(totals).toContainText(/Active employees\s*[\d,]+/)
  await expect(totals).toContainText(/USD\s[\d,]+\.\d\d/)
  await expect(distribution).toContainText('Choose a country')

  await page.getByLabel('Country').selectOption('India')
  await outliers.getByLabel('Show').selectOption('Below the median')
  await expect(page).toHaveURL('/insights?country=IN&pay=below')
  await expect(outliers.getByRole('row').nth(1)).toContainText('% of the median')
  const payLevels = await outliers.getByRole('cell', { name: '% of the median' }).allInnerTexts()
  // 79.96% is below 80%, and is shown as 80.0%.
  expect(payLevels.filter((level) => parseFloat(level) > 80)).toEqual([])

  await page.getByLabel('Job title').selectOption('Engineer')
  const address = /\/insights\?country=IN&pay=below&title=\d+$/
  async function expectChoices() {
    await expect(page).toHaveURL(address)
    await expect(page.getByLabel('Country')).toHaveValue('IN')
    await expect(page.getByLabel('Job title').locator('option:checked')).toHaveText('Engineer')
    await expect(breakdown).toContainText('Amounts are in INR, not converted.')
    await expect(breakdown.getByRole('row').nth(1)).toContainText(/India.*INR\s[\d,]+\.\d\d/)
    await expect(distribution.getByRole('listitem').first()).toContainText(
      /INR\s[\d,.]+ to under INR\s[\d,.]+: [\d,]+ (person|people)/,
    )
    await expect(outliers.getByRole('row').nth(1)).toContainText(/% of the median.*INR/)
  }
  await expectChoices()
  await page.reload()
  await expectChoices()

  const outlier = outliers.getByRole('row').nth(1).getByRole('link')
  const name = await outlier.innerText()
  await outlier.click()
  await expect(page.getByRole('heading', { name })).toBeFocused()
  await page.getByRole('link', { name: 'Back to insights' }).click()
  await expect(heading).toBeFocused()
  await expectChoices()

  await page.setViewportSize({ width: 640, height: 400 }) // a laptop at 200% zoom
  const payrollLines = await totals.getByText(/^USD\s[\d,.]+$/).evaluate((figure) => {
    const text = document.createRange()
    text.selectNodeContents(figure)
    return new Set([...text.getClientRects()].map(({ top }) => top)).size
  })
  expect(payrollLines).toBe(1)

  await page.setViewportSize({ width: 360, height: 740 }) // a phone
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)
  await expect(insights).toBeInViewport({ ratio: 1 })
  await page.getByRole('link', { name: 'Employees', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Employees' })).toBeFocused()
})
