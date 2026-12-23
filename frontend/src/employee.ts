import type { Money } from './format'

export interface Employee {
  id: number
  code: string
  name: string
  country: string
  department: string
  title: string
  hired_on: string
  deactivated_on: string | null
  salary: Money | null // null: the first salary has not started yet
}

export interface EmployeeDetails extends Employee {
  department_id: number
  title_id: number
}

/** Under this key the cache holds one employee. The id is the one in the address. */
export const employeeKey = (id: string | number) => ['employee', String(id)]

/** What links pass along: the list's search and filters, and a confirmation to show. */
export type PageState = { from?: string; message?: string } | null
