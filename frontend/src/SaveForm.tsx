import { Alert, Button, Stack, type TextFieldProps } from '@mui/material'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { ApiError, useApi } from './api'
import { employeeKey, type EmployeeDetails } from './employee'

type Values = Record<string, string>

interface Props {
  method: 'POST' | 'PATCH'
  path: string
  initial: Values // every field, under the name the API uses
  conflictField?: string // where a 409 is explained
  submitLabel: string
  onSaved: (employee: EmployeeDetails) => void
  onCancel?: () => void
  /** Draws the fields. `field` connects a TextField to its value and its error. */
  children: (field: (name: string, label: string) => TextFieldProps, values: Values) => ReactNode
}

/** The message for each invalid field, or nothing if no field is to blame. */
function fieldErrors(error: Error, conflictField?: string): Values {
  if (!(error instanceof ApiError)) return {}
  if (error.status === 409 && conflictField) return { [conflictField]: String(error.detail) }
  if (error.status !== 422 || !Array.isArray(error.detail)) return {}
  return Object.fromEntries(error.detail.map(({ loc, msg }) => [loc[1], msg]))
}

/** Sends a change to one employee. Typed values stay until it has been saved. */
export default function SaveForm(props: Props) {
  const { method, path, initial, conflictField, submitLabel, onSaved, onCancel, children } = props
  const api = useApi()
  const queryClient = useQueryClient()
  const form = useRef<HTMLFormElement>(null)
  const [values, setValues] = useState(initial)
  const [errors, setErrors] = useState<Values>({})
  useEffect(() => {
    form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
  }, [errors])

  const save = useMutation({
    mutationKey: ['save'],
    mutationFn: () => api<EmployeeDetails>(path, { method, body: JSON.stringify(values) }),
    onSuccess: async (employee) => {
      const queryKey = employeeKey(employee.id)
      await queryClient.cancelQueries({ queryKey }) // a late answer would be the old data
      queryClient.setQueryData(queryKey, employee)
      queryClient.removeQueries({ queryKey: ['employees'] })
    },
    onError: (error) => setErrors(fieldErrors(error, conflictField)),
  })

  function submit(event: FormEvent) {
    event.preventDefault()
    // Unlike save.isPending, this is already true for a second click in the same instant.
    if (queryClient.isMutating({ mutationKey: ['save'] })) return
    const empty = Object.keys(values).filter((name) => !values[name].trim())
    setErrors(Object.fromEntries(empty.map((name) => [name, 'Fill in this field'])))
    if (empty.length === 0) save.mutate(undefined, { onSuccess: onSaved })
    else save.reset()
  }

  const field = (name: string, label: string): TextFieldProps => ({
    id: name,
    label,
    required: true,
    value: values[name],
    onChange: (event) => setValues({ ...values, [name]: event.target.value }),
    error: name in errors,
    helperText: errors[name],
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
        {onCancel && <Button onClick={onCancel}>Cancel</Button>}
      </Stack>
    </Stack>
  )
}
