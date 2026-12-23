import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from '@mui/material'
import { useQuery } from '@tanstack/react-query'
import { useRef } from 'react'
import { useApi } from './api'
import { employeeKey, type EmployeeDetails, type SalaryRecord } from './employee'
import { formatDate, formatMoney } from './format'

const STATUS = {
  current: 'Current',
  past: 'Past',
  planned: 'Planned, not in force yet',
  replaced: 'Corrected by a later entry',
  not_applied: 'Not applied, starts after the leaving date',
}

export default function SalaryHistory({ employee }: { employee: EmployeeDetails }) {
  const api = useApi()
  const heading = useRef<HTMLHeadingElement>(null)
  const history = useQuery({
    // Below the employee's own key, so that every save also loads the history again.
    queryKey: [...employeeKey(employee.id), 'salaries'],
    queryFn: () => api<{ items: SalaryRecord[] }>(`/api/employees/${employee.id}/salaries`),
    retry: false,
  })

  function retry() {
    history.refetch()
    heading.current?.focus() // the button disappears, and would take the focus with it
  }
  function statusText(status: SalaryRecord['status']) {
    // It may still be paid until the leaving date, but no other salary will follow it.
    return status === 'current' && employee.deactivated_on ? 'Last salary' : STATUS[status]
  }

  return (
    <Box>
      <Typography
        id="salary-history"
        variant="h6"
        component="h3"
        ref={heading}
        tabIndex={-1}
        sx={{ outline: 'none' }}
      >
        Salary history
      </Typography>
      {history.isPending && <CircularProgress aria-label="Loading salary history" />}
      {history.isError && (
        <Alert severity="error" action={<Button onClick={retry}>Try again</Button>}>
          The salary history could not be loaded.
        </Alert>
      )}
      {history.data?.items.length === 0 && <Typography>There are no salary records.</Typography>}
      {!!history.data?.items.length && (
        // The table scrolls sideways inside this box on a phone, so that the page does not.
        <TableContainer tabIndex={0} role="region" aria-label="Salary history table">
          <Table
            size="small"
            aria-labelledby="salary-history"
            sx={{ '& th, & td': { px: { xs: 1, sm: 2 } } }} // keeps the status in view on a phone
          >
            <TableHead>
              <TableRow>
                <TableCell align="right">Amount</TableCell>
                <TableCell>Start date</TableCell>
                <TableCell>Status</TableCell>
                <TableCell>Reason</TableCell>
                <TableCell>Entered by</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {history.data.items.map((record) => (
                <TableRow key={record.id}>
                  <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>
                    {formatMoney(record.salary)}
                  </TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>{formatDate(record.effective_on)}</TableCell>
                  <TableCell sx={{ minWidth: 84 }}>{statusText(record.status)}</TableCell>
                  <TableCell sx={{ minWidth: 200, overflowWrap: 'anywhere' }}>{record.reason}</TableCell>
                  <TableCell>{record.created_by ?? 'Imported'}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}
    </Box>
  )
}
