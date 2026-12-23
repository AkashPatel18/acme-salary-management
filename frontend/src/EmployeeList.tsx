import {
  Alert,
  Box,
  Button,
  LinearProgress,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TablePagination,
  TableRow,
  TableSortLabel,
  Typography,
} from '@mui/material'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { ApiError, useApi } from './api'
import EmployeeFilters, { type Reference } from './EmployeeFilters'
import { formatDate, formatMoney, type Money } from './format'
import { withParam } from './searchParams'

interface Employee {
  id: number
  code: string
  name: string
  country: string
  department: string
  title: string
  hired_on: string
  deactivated_on: string | null
  salary: Money | null
}

interface EmployeePage {
  items: Employee[]
  total: number
  page: number
  page_size: number
}

const COLUMNS = [
  { label: 'Code', sort: 'code' },
  { label: 'Name', sort: 'name' },
  { label: 'Salary', sort: 'salary', align: 'right' }, // early, to be in view on a phone
  { label: 'Country' },
  { label: 'Department' },
  { label: 'Job title' },
  { label: 'Hired', sort: 'hired_on' },
] as const

function EmployeeTable({ employees }: { employees: Employee[] }) {
  const [searchParams, setSearchParams] = useSearchParams()
  const sort = searchParams.get('sort') ?? 'name'
  const direction = sort.startsWith('-') ? 'desc' : 'asc'

  return (
    // The table scrolls sideways inside this box on a phone, so that the page does not.
    <TableContainer tabIndex={0} role="region" aria-label="Employee table">
      <Table size="small" sx={{ whiteSpace: 'nowrap' }}>
        <TableHead>
          <TableRow>
            {COLUMNS.map((column) => {
              if (!('sort' in column)) return <TableCell key={column.label}>{column.label}</TableCell>
              const active = sort.replace('-', '') === column.sort
              const next = active && direction === 'asc' ? `-${column.sort}` : column.sort
              return (
                <TableCell
                  key={column.label}
                  align={'align' in column ? column.align : undefined}
                  sortDirection={active && direction} // sets aria-sort
                >
                  <TableSortLabel
                    active={active}
                    direction={active ? direction : 'asc'}
                    onClick={() => setSearchParams(withParam(searchParams, 'sort', next))}
                  >
                    {column.label}
                  </TableSortLabel>
                </TableCell>
              )
            })}
          </TableRow>
        </TableHead>
        <TableBody>
          {employees.map((employee) => (
            <TableRow key={employee.id}>
              <TableCell>{employee.code}</TableCell>
              <TableCell component="th" scope="row">
                <span>{employee.name}</span>
                {employee.deactivated_on && (
                  <Typography variant="body2" color="textSecondary">
                    Left {formatDate(employee.deactivated_on)}
                  </Typography>
                )}
              </TableCell>
              <TableCell align="right">
                {employee.salary ? formatMoney(employee.salary) : 'Not started'}
              </TableCell>
              <TableCell>{employee.country}</TableCell>
              <TableCell>{employee.department}</TableCell>
              <TableCell>{employee.title}</TableCell>
              <TableCell>{formatDate(employee.hired_on)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  )
}

export default function EmployeeList() {
  const api = useApi()
  const [searchParams, setSearchParams] = useSearchParams()
  const heading = useRef<HTMLHeadingElement>(null)
  // The login form is gone, so without this the keyboard focus would be nowhere.
  useEffect(() => heading.current?.focus(), [])

  const reference = useQuery({
    queryKey: ['reference'],
    queryFn: () => api<Reference>('/api/reference'),
    staleTime: Infinity,
    retry: false,
  })
  // The address holds the search, filters, sort and page, under the names the API uses.
  // Each address has its own cache entry, so a late reply cannot replace a newer one.
  const query = searchParams.toString()
  const employees = useQuery({
    queryKey: ['employees', query],
    queryFn: () => api<EmployeePage>(`/api/employees?${query}`),
    placeholderData: keepPreviousData,
    retry: false,
  })

  /** For buttons that disappear once they have worked, which would lose the focus. */
  function andFocusHeading(action: () => void) {
    return () => {
      action()
      heading.current?.focus()
    }
  }

  // A new key gives EmployeeFilters a fresh start, without a search still being typed.
  const [timesCleared, setTimesCleared] = useState(0)
  function clear() {
    setSearchParams({})
    setTimesCleared(timesCleared + 1)
  }
  const clearFilters = <Button onClick={andFocusHeading(clear)}>Clear filters</Button>

  function problem() {
    if (employees.error instanceof ApiError && employees.error.status === 422) {
      return (
        <Alert severity="error" action={clearFilters}>
          This address has a filter, sort or page that is not valid.
        </Alert>
      )
    }
    function retry() {
      if (employees.isError) employees.refetch()
      if (reference.isError) reference.refetch()
    }
    return (
      <Alert severity="error" action={<Button onClick={andFocusHeading(retry)}>Try again</Button>}>
        The employees or filters could not be loaded.
      </Alert>
    )
  }

  function results({ items, total, page_size }: EmployeePage) {
    if (total === 0) {
      return (
        <Alert severity="info" action={clearFilters}>
          No employees match.
        </Alert>
      )
    }
    if (items.length === 0) {
      const toFirstPage = () => setSearchParams(withParam(searchParams, 'page', ''))
      return (
        <Alert severity="info" action={<Button onClick={andFocusHeading(toFirstPage)}>First page</Button>}>
          There is nobody on this page.
        </Alert>
      )
    }
    const lastPage = Math.ceil(total / page_size)
    const page = Math.min(Number(searchParams.get('page') ?? 1), lastPage)
    return (
      <>
        <EmployeeTable employees={items} />
        <TablePagination
          component="div"
          count={total}
          page={page - 1} // MUI counts pages from 0
          rowsPerPage={page_size}
          rowsPerPageOptions={[]}
          showFirstButton
          showLastButton
          onPageChange={(_, next) =>
            setSearchParams(withParam(searchParams, 'page', String(next + 1)))
          }
        />
      </>
    )
  }

  const rateDate = reference.data?.currencies[0]?.rate_date

  return (
    <Stack spacing={2}>
      <Box>
        <Typography variant="h5" component="h2" ref={heading} tabIndex={-1} sx={{ outline: 'none' }}>
          Employees
        </Typography>
        <Typography role="status">
          {employees.data &&
            `${employees.data.total.toLocaleString('en')} ${employees.data.total === 1 ? 'employee' : 'employees'}`}
        </Typography>
        <Typography variant="body2" color="textSecondary">
          Salary is annual gross pay in local currency. Sorting by salary compares values in USD
          at fixed rates{rateDate && ` from ${formatDate(rateDate)}`}.
        </Typography>
      </Box>
      <EmployeeFilters key={timesCleared} reference={reference.data} />
      {/* The space is always there, so that the table does not jump. */}
      <Box sx={{ height: 4 }}>
        {employees.isFetching && <LinearProgress aria-label="Loading employees" />}
      </Box>
      {(employees.isError || reference.isError) && problem()}
      {employees.data && results(employees.data)}
    </Stack>
  )
}
