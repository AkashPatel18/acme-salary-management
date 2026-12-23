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

export interface SalaryRecord {
  id: number
  salary: Money
  effective_on: string
  reason: string
  created_by: string | null // null: it was imported
  created_at: string
  status: 'replaced' | 'not_applied' | 'planned' | 'current' | 'past'
}

/** Under this key the cache holds one employee, or without an id, all of them. */
export const employeeKey = (id?: string | number) =>
  id === undefined ? ['employee'] : ['employee', String(id)]

/** What links pass along: the search of the page they are on, whether that page is the
 * insights or the list, and a confirmation to show. */
export type PageState = { from?: string; insights?: boolean; message?: string } | null
