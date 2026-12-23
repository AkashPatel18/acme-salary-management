/** What the API answers in tests. */
export const REFERENCE = {
  countries: [
    { code: 'DE', name: 'Germany', currency: 'EUR' },
    { code: 'JP', name: 'Japan', currency: 'JPY' },
  ],
  departments: [{ id: 2, name: 'Engineering' }],
  titles: [{ id: 3, name: 'Lead Engineer' }],
  currencies: [{ code: 'EUR', minor_units: 2, usd_rate: '1.100000', rate_date: '2026-12-01' }],
}

export function person(name: string, changes = {}) {
  return {
    id: 1,
    code: 'E00001',
    name,
    country: 'Germany',
    department: 'Engineering',
    title: 'Lead Engineer',
    hired_on: '2024-03-01',
    deactivated_on: null,
    salary: { amount: '85000.00', currency: 'EUR' },
    ...changes,
  }
}

export function pageOf(items: object[], total = items.length) {
  return Response.json({ items, total, page: 1, page_size: 25 })
}
