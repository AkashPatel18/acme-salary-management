import { Alert, Box, Button, CircularProgress, TextField } from '@mui/material'
import type { EmployeeDetails } from './employee'
import { formatDate, formatSalary } from './format'
import { useReference } from './reference'
import SaveForm from './SaveForm'

const DATE = { inputLabel: { shrink: true } }
const SELECT = { select: { native: true }, inputLabel: { shrink: true } }

function Fixed({ label, value, reason }: { label: string; value: string; reason: string }) {
  return (
    <TextField
      variant="filled" // looks different from the fields that can be changed
      label={label}
      value={value}
      helperText={reason}
      slotProps={{ input: { readOnly: true } }}
    />
  )
}

function Options({ rows }: { rows: { value: string | number; label: string }[] }) {
  return [{ value: '', label: 'Choose' }, ...rows].map(({ value, label }) => (
    <option key={value} value={value}>
      {label}
    </option>
  ))
}

interface Props {
  employee?: EmployeeDetails // given when editing, missing when adding
  onSaved: (employee: EmployeeDetails) => void
  onCancel?: () => void
}

export default function EmployeeForm({ employee, onSaved, onCancel }: Props) {
  const reference = useReference()
  if (reference.isError) {
    return (
      <Alert severity="error" action={<Button onClick={() => reference.refetch()}>Try again</Button>}>
        The form could not be loaded.
      </Alert>
    )
  }
  if (!reference.data) return <CircularProgress aria-label="Loading" />

  const { countries, departments, titles } = reference.data
  const byId = (rows: { id: number; name: string }[]) =>
    rows.map(({ id, name }) => ({ value: id, label: name }))
  const editable = {
    name: employee?.name ?? '',
    department: String(employee?.department_id ?? ''),
    title: String(employee?.title_id ?? ''),
  }

  return (
    <Box sx={{ maxWidth: 480 }}>
      <SaveForm
        method={employee ? 'PATCH' : 'POST'}
        path={employee ? `/api/employees/${employee.id}` : '/api/employees'}
        initial={employee ? editable : { ...editable, code: '', country: '', hired_on: '', salary: '' }}
        conflictField="code"
        submitLabel={employee ? 'Save' : 'Add employee'}
        onSaved={onSaved}
        onCancel={onCancel}
      >
        {(field, values) => {
          const currency = countries.find(({ code }) => code === values.country)?.currency
          return (
            <>
              {employee ? (
                <Fixed label="Employee code" value={employee.code} reason="A code always belongs to the same person." />
              ) : (
                <TextField {...field('code', 'Employee code')} />
              )}
              <TextField {...field('name', 'Full name')} />
              {employee ? (
                <Fixed
                  label="Country"
                  value={employee.country}
                  reason="A move to another country changes the currency and contract, which this app does not cover."
                />
              ) : (
                <TextField {...field('country', 'Country')} select slotProps={SELECT}>
                  <Options rows={countries.map(({ code, name }) => ({ value: code, label: name }))} />
                </TextField>
              )}
              <TextField {...field('department', 'Department')} select slotProps={SELECT}>
                <Options rows={byId(departments)} />
              </TextField>
              <TextField {...field('title', 'Job title')} select slotProps={SELECT}>
                <Options rows={byId(titles)} />
              </TextField>
              {employee ? (
                <>
                  <Fixed
                    label="Hire date"
                    value={formatDate(employee.hired_on)}
                    reason="The salary history starts on this date."
                  />
                  <Fixed
                    label="Annual gross salary"
                    value={formatSalary(employee.salary)}
                    reason="Not changed here, because every salary change needs a date and a reason."
                  />
                </>
              ) : (
                <>
                  <TextField {...field('hired_on', 'Hire date')} type="date" slotProps={DATE} />
                  <TextField
                    {...field('salary', `Annual gross salary${currency ? ` (${currency})` : ''}`)}
                    slotProps={{ htmlInput: { inputMode: 'decimal' } }}
                  />
                </>
              )}
            </>
          )
        }}
      </SaveForm>
    </Box>
  )
}
