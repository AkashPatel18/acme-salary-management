export interface Money {
  amount: string
  currency: string
}

/** Browsers format a string of digits exactly, without turning it into a float first. */
export function formatMoney({ amount, currency }: Money) {
  return new Intl.NumberFormat('en', {
    style: 'currency',
    currency,
    currencyDisplay: 'code', // "$" could be USD or SGD
  }).format(amount as `${number}`)
}

export function formatSalary(salary: Money | null) {
  return salary ? formatMoney(salary) : 'Not started'
}

/** A date without a time, such as 2026-12-01, is midnight UTC in JavaScript. */
export function formatDate(date: string) {
  return new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' }).format(
    new Date(date),
  )
}
