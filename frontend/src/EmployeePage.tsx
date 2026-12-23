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
import { employeeKey, type EmployeeDetails, type PageState } from './employee'
import EmployeeForm from './EmployeeForm'
import { formatDate, formatSalary } from './format'
import Page, { NotFound } from './Page'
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

function LoadedEmployee({ employee }: { employee: EmployeeDetails }) {
  const state = useLocation().state as PageState
  const [message, setMessage] = useState(state?.message)
  const [open, setOpen] = useState<'edit' | 'deactivate' | null>(null)
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  // Shown once: a refresh must not say again that someone was added.
  useEffect(() => {
    if (state?.message) navigate('.', { replace: true, state: { from: state.from } })
  }, [state, navigate])

  function start(what: 'edit' | 'deactivate') {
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
      <Details employee={employee} />
      <Stack direction="row" spacing={1}>
        <Button variant="contained" onClick={() => start('edit')}>
          Edit
        </Button>
        {!employee.deactivated_on && (
          <Button color="error" onClick={() => start('deactivate')}>
            Deactivate
          </Button>
        )}
      </Stack>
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

  // The key starts afresh for another person, so that no open form carries over.
  if (employee.data) return <LoadedEmployee key={employee.data.id} employee={employee.data} />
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
