import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Dialog,
  DialogContent,
  DialogContentText,
  DialogTitle,
  Stack,
  TextField,
  Typography,
} from '@mui/material'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import { ApiError, useApi } from './api'
import { employeeKey, type EmployeeDetails, type PageState, type SalaryRecord } from './employee'
import EmployeeForm from './EmployeeForm'
import { formatDate, formatSalary } from './format'
import Page, { focusHeading, NotFound } from './Page'
import { useReference } from './reference'
import SalaryHistory from './SalaryHistory'
import SaveForm, { SAVE } from './SaveForm'

function Details({ employee }: { employee: EmployeeDetails }) {
  const rows = [
    ['Employee code', employee.code],
    ['Country', employee.country],
    ['Department', employee.department],
    ['Job title', employee.title],
    ['Hire date', formatDate(employee.hired_on)],
    ['Leaving date', employee.deactivated_on && formatDate(employee.deactivated_on)],
    [employee.deactivated_on ? 'Last salary' : 'Current salary', formatSalary(employee.salary)],
  ]

  return (
    <Box
      component="dl"
      sx={{ display: 'grid', gridTemplateColumns: 'auto 1fr', columnGap: 3, rowGap: 1, m: 0 }}
    >
      {rows.map(
        ([label, value]) =>
          value && (
            <Box key={label} sx={{ display: 'contents' }}>
              <Typography component="dt" color="textSecondary">
                {label}
              </Typography>
              <Typography component="dd" sx={{ m: 0, overflowWrap: 'anywhere' }}>
                {value}
              </Typography>
            </Box>
          ),
      )}
    </Box>
  )
}

interface DialogProps {
  employee: EmployeeDetails
  onSaved: () => void
  onCancel: () => void
}

function DeactivateDialog({ employee, onSaved, onCancel }: DialogProps) {
  return (
    <Dialog open onClose={onCancel} aria-labelledby="deactivate-title">
      <DialogTitle id="deactivate-title">Deactivate {employee.name}?</DialogTitle>
      <DialogContent>
        <DialogContentText sx={{ mb: 3 }}>
          Their record and salary history are kept, but this cannot be undone in the app.
        </DialogContentText>
        <SaveForm
          method="POST"
          path={`/api/employees/${employee.id}/deactivate`}
          initial={{ deactivated_on: '' }}
          conflictField="deactivated_on"
          submitLabel="Deactivate"
          onSaved={onSaved}
          onCancel={onCancel}
        >
          {(field) => (
            <TextField
              {...field('deactivated_on', 'Leaving date')}
              type="date"
              slotProps={{ inputLabel: { shrink: true } }}
            />
          )}
        </SaveForm>
      </DialogContent>
    </Dialog>
  )
}

function ChangeSalaryDialog({ employee, onSaved, onCancel }: DialogProps) {
  // Not from the current salary, which is missing before the first one has started.
  const countries = useReference().data?.countries
  const currency = countries?.find(({ name }) => name === employee.country)?.currency

  return (
    <Dialog open onClose={onCancel} aria-labelledby="change-salary-title">
      <DialogTitle id="change-salary-title">Change salary of {employee.name}</DialogTitle>
      <DialogContent>
        <DialogContentText>
          Current salary: {formatSalary(employee.salary)}. Salaries are annual gross pay.
        </DialogContentText>
        <DialogContentText sx={{ mb: 3 }}>
          To correct an entry, use its start date again. Both stay in the history.
        </DialogContentText>
        <SaveForm<SalaryRecord>
          method="POST"
          path={`/api/employees/${employee.id}/salaries`}
          initial={{ amount: '', effective_on: '', reason: '' }}
          conflictField="effective_on"
          submitLabel="Save change"
          onSaved={onSaved}
          onCancel={onCancel}
        >
          {(field) => (
            <>
              <TextField
                {...field('amount', `New salary${currency ? ` (${currency})` : ''}`)}
                slotProps={{ htmlInput: { inputMode: 'decimal' } }}
              />
              <TextField
                {...field('effective_on', 'Start date', 'Starts at midnight UTC')}
                type="date"
                slotProps={{ inputLabel: { shrink: true } }}
              />
              <TextField {...field('reason', 'Reason')} />
            </>
          )}
        </SaveForm>
      </DialogContent>
    </Dialog>
  )
}

interface LoadedProps {
  employee: EmployeeDetails
  outdated: boolean // loading them again has failed
  onRetry: () => void
}

function LoadedEmployee({ employee, outdated, onRetry }: LoadedProps) {
  const state = useLocation().state as PageState
  const [message, setMessage] = useState(state?.message)
  const [open, setOpen] = useState<'edit' | 'salary' | 'deactivate' | null>(null)
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  // Shown once: a refresh must not say again that someone was added.
  useEffect(() => {
    if (state?.message) navigate('.', { replace: true, state: { ...state, message: undefined } })
  }, [state, navigate])

  // Someone who has left has no button for a closed dialog to give the focus back to.
  useEffect(() => {
    if (employee.deactivated_on && !open) focusHeading()
  }, [employee.deactivated_on, open])

  function start(what: 'edit' | 'salary' | 'deactivate') {
    setOpen(what)
    setMessage(undefined)
  }
  /** For Cancel, Escape and a click outside. A change being sent can no longer be stopped. */
  function cancel() {
    if (!queryClient.isMutating({ mutationKey: SAVE })) setOpen(null)
  }
  function finish(done: string) {
    setOpen(null)
    setMessage(done)
  }

  if (open === 'edit') {
    return (
      <Page title={`Edit ${employee.name}`}>
        <EmployeeForm
          employee={employee}
          onSaved={() => finish('Changes saved.')}
          onCancel={cancel}
        />
      </Page>
    )
  }
  return (
    <Page title={employee.name} message={message}>
      {outdated && (
        <Alert severity="warning" action={<Button onClick={onRetry}>Try again</Button>}>
          The latest details could not be loaded. These may be out of date.
        </Alert>
      )}
      <Details employee={employee} />
      <Stack direction="row" spacing={1} useFlexGap sx={{ flexWrap: 'wrap' }}>
        <Button variant="contained" onClick={() => start('edit')}>
          Edit
        </Button>
        {!employee.deactivated_on && (
          <>
            <Button variant="outlined" onClick={() => start('salary')}>
              Change salary
            </Button>
            <Button color="error" onClick={() => start('deactivate')}>
              Deactivate
            </Button>
          </>
        )}
      </Stack>
      <SalaryHistory employee={employee} />
      {open === 'salary' && (
        <ChangeSalaryDialog
          employee={employee}
          onSaved={() => finish('Salary change saved.')}
          onCancel={cancel}
        />
      )}
      {open === 'deactivate' && (
        <DeactivateDialog
          employee={employee}
          onSaved={() => finish(`${employee.name} was deactivated.`)}
          onCancel={cancel}
        />
      )}
    </Page>
  )
}

export default function EmployeePage() {
  const { id = '' } = useParams()
  const api = useApi()
  const employee = useQuery({
    queryKey: employeeKey(id),
    queryFn: () => api<EmployeeDetails>(`/api/employees/${encodeURIComponent(id)}`),
    retry: false,
  })

  function retry() {
    employee.refetch()
    focusHeading()
  }

  if (employee.data) {
    return (
      <LoadedEmployee
        key={employee.data.id} // starts afresh for another person, without an open form
        employee={employee.data}
        outdated={employee.isError}
        onRetry={retry}
      />
    )
  }
  if (!employee.isError) return <CircularProgress aria-label="Loading" />
  // 422 means that the address does not hold a number.
  if (employee.error instanceof ApiError && [404, 422].includes(employee.error.status)) {
    return <NotFound />
  }
  return (
    <Page title="Employee">
      <Alert severity="error" action={<Button onClick={() => employee.refetch()}>Try again</Button>}>
        The employee could not be loaded.
      </Alert>
    </Page>
  )
}
