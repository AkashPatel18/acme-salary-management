import { Alert, Button, Stack, type TextFieldProps } from '@mui/material'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { ApiError, useApi } from './api'
import { employeeKey, type EmployeeDetails } from './employee'

type Values = Record<string, string>

const IDS = ['department', 'title'] // numbers in the API, text in a form
export const SAVE = ['save'] // marks a save, so that a page can tell one is being sent

interface Props<Saved> {
  method: 'POST' | 'PATCH'
  path: string
  initial: Values // every field, under the name the API uses
  conflictField?: string // where a 409 is explained
  submitLabel: string
  onSaved: (saved: Saved) => void
  onCancel?: () => void
  /** Draws the fields. `field` connects a TextField to its value and its error or hint. */
  children: (
    field: (name: string, label: string, hint?: string) => TextFieldProps,
    values: Values,
  ) => ReactNode
}

/** The message for each invalid field, or nothing if no field is to blame. */
function fieldErrors(error: Error, conflictField?: string): Values {
  if (!(error instanceof ApiError)) return {}
  if (error.status === 409 && conflictField) return { [conflictField]: String(error.detail) }
  if (error.status !== 422 || !Array.isArray(error.detail)) return {}
  return Object.fromEntries(error.detail.map(({ loc, msg }) => [loc[1], msg]))
}

/** Sends a change to one employee. Typed values stay until it has been saved. The API
 * answers with the employee, or with the new salary record: then use SaveForm<SalaryRecord>. */
export default function SaveForm<Saved extends { id: number } = EmployeeDetails>(
  props: Props<Saved>,
) {
  const { method, path, initial, conflictField, submitLabel, onSaved, onCancel, children } = props
  const api = useApi()
  const queryClient = useQueryClient()
  const form = useRef<HTMLFormElement>(null)
  const [values, setValues] = useState(initial)
  const [errors, setErrors] = useState<Values>({})
  useEffect(() => {
    form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
  }, [errors])

  // All of them, because /employees/01 has its own copy of employee 1.
  async function refreshEmployees() {
    // A first answer still on its way would count as new, although it is older.
    await queryClient.cancelQueries({ queryKey: employeeKey() })
    await queryClient.invalidateQueries({ queryKey: employeeKey() })
  }
  const save = useMutation({
    mutationKey: SAVE,
    networkMode: 'always', // offline, fail at once instead of waiting with the form locked
    mutationFn: () =>
      api<Saved>(path, {
        method,
        body: JSON.stringify(values, (name, value) => (IDS.includes(name) ? Number(value) : value)),
      }),
    onSuccess: async (saved) => {
      // Only an employee has a code. A salary record must not be stored as an employee.
      if ('code' in saved) queryClient.setQueryData(employeeKey(saved.id), saved)
      // Forgets every list and insight, and loads again the one on screen if the user has gone back.
      queryClient.resetQueries({ queryKey: ['employees'] })
      queryClient.resetQueries({ queryKey: ['insights'] })
      await refreshEmployees()
    },
    onError: (error) => {
      setErrors(fieldErrors(error, conflictField))
      // The page is out of date, for example because the person has left.
      if (error instanceof ApiError && error.status === 409) refreshEmployees()
    },
  })

  function submit(event: FormEvent) {
    event.preventDefault()
    if (save.isPending) return
    const empty = Object.keys(values).filter((name) => !values[name].trim())
    setErrors(Object.fromEntries(empty.map((name) => [name, 'Fill in this field'])))
    if (empty.length === 0) save.mutate(undefined, { onSuccess: onSaved })
    else save.reset()
  }

  const field = (name: string, label: string, hint?: string): TextFieldProps => ({
    id: name,
    label,
    required: true,
    value: values[name],
    onChange: (event) => setValues({ ...values, [name]: event.target.value }),
    error: name in errors,
    helperText: errors[name] ?? hint,
  })
  const unexplained = save.isError && !Object.keys(errors).some((name) => name in values)

  return (
    <Stack component="form" ref={form} noValidate autoComplete="off" spacing={2} onSubmit={submit}>
      {unexplained && (
        <Alert severity="error">This could not be saved. Your entries are still here. Try again.</Alert>
      )}
      {children(field, values)}
      <Stack direction="row" spacing={1}>
        {/* Not `disabled`, which would lose the keyboard focus. */}
        <Button type="submit" variant="contained" aria-disabled={save.isPending}>
          {submitLabel}
        </Button>
        {onCancel && (
          <Button aria-disabled={save.isPending} onClick={onCancel}>
            Cancel
          </Button>
        )}
      </Stack>
    </Stack>
  )
}
