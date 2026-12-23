import {
  Alert,
  Box,
  Button,
  LinearProgress,
  Link,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from '@mui/material'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, type ChangeEvent } from 'react'
import { ApiError, useApi } from './api'
import { forgetLists } from './employee'
import { formatDate, formatMoney, type Money } from './format'
import Page, { focusHeading } from './Page'
import { SAVE } from './SaveForm'

interface ValidRow {
  line: number
  code: string
  name: string
  country: string
  department: string
  title: string
  hired_on: string
  salary: Money
}

interface InvalidRow {
  line: number
  errors: Record<string, string> // by column, or under "row" for the row as a whole
}

const LARGEST = 1_000_000 // bytes
const SHOWN = 25
const TEMPLATE = [
  'code,name,country,department,title,hired_on,salary',
  'NEW001,Robin Example,DE,Engineering,Engineer,2026-01-15,65000.00',
].join('\r\n')
const LABELS: Record<string, string> = {
  code: 'Code',
  name: 'Name',
  country: 'Country',
  department: 'Department',
  title: 'Job title',
  hired_on: 'Hire date',
  salary: 'Salary',
}

/** The message is for the user. */
class FileProblem extends Error {}

async function readText(file: File) {
  if (file.size > LARGEST) {
    throw new FileProblem('This file is larger than 1 MB. Split it into smaller files.')
  }
  const bytes = await file.arrayBuffer()
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes) // also drops Excel's mark
  } catch {
    throw new FileProblem('This file is not UTF-8 text. In Excel, save it as "CSV UTF-8".')
  }
}

/** What is wrong with the file itself, or nothing if trying again could help. */
function fileProblem(error: Error) {
  if (error instanceof FileProblem) return error.message
  if (error instanceof ApiError && error.status === 422 && Array.isArray(error.detail)) {
    return `${error.detail[0]?.msg}.`
  }
}

const employees = (count: number) => `${count} ${count === 1 ? 'employee' : 'employees'}`
const haveProblems = (count: number) => `${count} ${count === 1 ? 'has' : 'have'} problems`

function Problems({ rows }: { rows: InvalidRow[] }) {
  return (
    <Table size="small" aria-label="Rows with problems">
      <TableHead>
        <TableRow>
          <TableCell align="right">Line</TableCell>
          <TableCell sx={{ width: '100%' }}>Problems</TableCell>
        </TableRow>
      </TableHead>
      <TableBody>
        {rows.map(({ line, errors }) => (
          <TableRow key={line} sx={{ verticalAlign: 'top' }}>
            <TableCell align="right">{line}</TableCell>
            <TableCell>
              {Object.entries(errors).map(([column, reason]) => (
                <div key={column}>
                  {LABELS[column] && `${LABELS[column]}: `}
                  {reason}
                </div>
              ))}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

function People({ rows }: { rows: ValidRow[] }) {
  return (
    <Box>
      {/* The table scrolls sideways inside this box on a phone, so that the page does not. */}
      <TableContainer tabIndex={0} role="region" aria-label="Employees to add">
        <Table size="small" sx={{ whiteSpace: 'nowrap' }}>
          <TableHead>
            <TableRow>
              <TableCell>Code</TableCell>
              <TableCell>Name</TableCell>
              <TableCell align="right">Salary</TableCell>
              <TableCell>Country</TableCell>
              <TableCell>Department</TableCell>
              <TableCell>Job title</TableCell>
              <TableCell>Hired</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.slice(0, SHOWN).map((row) => (
              <TableRow key={row.line}>
                <TableCell>{row.code}</TableCell>
                <TableCell component="th" scope="row">
                  {row.name}
                </TableCell>
                <TableCell align="right">{formatMoney(row.salary)}</TableCell>
                <TableCell>{row.country}</TableCell>
                <TableCell>{row.department}</TableCell>
                <TableCell>{row.title}</TableCell>
                <TableCell>{formatDate(row.hired_on)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
      {rows.length > SHOWN && (
        <Typography sx={{ mt: 1 }}>And {rows.length - SHOWN} more.</Typography>
      )}
    </Box>
  )
}

export default function ImportEmployees() {
  const api = useApi()
  const queryClient = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  // useMutation shows only its latest call. So another file clears the last answer, and an
  // answer that comes late is ignored.
  const check = useMutation({
    networkMode: 'always', // offline, fail at once instead of waiting
    mutationFn: async (file: File) => {
      const csv = await readText(file)
      const body = JSON.stringify({ csv })
      const rows = await api<{ valid: ValidRow[]; invalid: InvalidRow[] }>(
        '/api/employees/import/preview',
        { method: 'POST', body },
      )
      return { ...rows, body } // the import sends exactly what was checked
    },
  })
  const save = useMutation({
    mutationKey: SAVE,
    networkMode: 'always',
    mutationFn: (body: string) =>
      api<{ added: number; invalid: InvalidRow[] }>('/api/employees/import', {
        method: 'POST',
        body,
      }),
    onSuccess: () => forgetLists(queryClient),
  })

  /** Known at once, while save.isPending is only updated with the next drawing. */
  const isSaving = () => queryClient.isMutating({ mutationKey: SAVE }) > 0

  function checkFile(file: File) {
    save.reset()
    check.mutate(file)
  }
  function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (file && !isSaving()) checkFile(file)
    event.target.value = '' // so that the same file can be chosen again after a correction
  }
  function add() {
    if (check.data && !isSaving()) save.mutate(check.data.body)
  }
  /** For buttons that disappear, which would take the keyboard focus with them. */
  function andFocusHeading(action: () => void) {
    return () => {
      action()
      focusHeading()
    }
  }

  function checkProblem(error: Error, file: File) {
    const reason = fileProblem(error)
    if (reason) return <Alert severity="error">{reason}</Alert>
    const retry = andFocusHeading(() => checkFile(file))
    return (
      <Alert severity="error" action={<Button onClick={retry}>Try again</Button>}>
        The file could not be checked.
      </Alert>
    )
  }
  function saveProblem(error: Error, file: File) {
    if (error instanceof ApiError && error.status === 409) {
      const checkAgain = andFocusHeading(() => checkFile(file))
      return (
        <Alert severity="error" action={<Button onClick={checkAgain}>Check again</Button>}>
          Somebody else has just used a code from this file. Nothing was saved.
        </Alert>
      )
    }
    return (
      <Alert severity="error" action={<Button onClick={andFocusHeading(add)}>Try again</Button>}>
        The employees could not be saved.
      </Alert>
    )
  }

  const file = check.variables
  const saved = save.data
  const valid = saved ? [] : (check.data?.valid ?? [])
  const invalid = (saved ?? check.data)?.invalid ?? []

  function summary() {
    if (saved) {
      const were = invalid.length === 1 ? 'was' : 'were'
      return invalid.length > 0 && `${haveProblems(invalid.length)} and ${were} not added`
    }
    return check.data && `${valid.length} can be added, ${haveProblems(invalid.length)}`
  }

  return (
    <Page
      title="Import employees"
      message={
        saved?.added
          ? `${employees(saved.added)} ${saved.added === 1 ? 'was' : 'were'} added.`
          : undefined
      }
    >
      <Typography>
        Choose a CSV file with up to 1,000 employees and these columns, in any order: code, name,
        country, department, title, hired_on and salary.
      </Typography>
      <Typography>
        Country is a two-letter code such as DE. Department and title are names used in this app.
        Dates look like 2026-01-15. Salary is annual gross pay in the currency of the country, such
        as 65000.00.
      </Typography>
      <Box>
        <Link
          href={`data:text/csv;charset=utf-8,${encodeURIComponent(TEMPLATE)}`}
          download="employees-template.csv"
        >
          Download a template
        </Link>
      </Box>
      <Stack direction="row" spacing={2} useFlexGap sx={{ alignItems: 'center' }}>
        <input
          ref={input}
          type="file"
          accept=".csv,text/csv"
          aria-label="CSV file"
          hidden // the button opens it, also from the keyboard
          onChange={choose}
        />
        <Button
          variant={valid.length > 0 ? 'outlined' : 'contained'}
          aria-disabled={save.isPending}
          sx={{ flexShrink: 0 }}
          onClick={() => !isSaving() && input.current?.click()}
        >
          Choose a CSV file
        </Button>
        {file && <Typography sx={{ overflowWrap: 'anywhere' }}>{file.name}</Typography>}
      </Stack>
      {check.isPending && <LinearProgress aria-label="Checking the file" />}
      {check.error && file && checkProblem(check.error, file)}
      <Typography role="status">{summary()}</Typography>
      {save.error && file && saveProblem(save.error, file)}
      {valid.length > 0 && (
        <Box>
          <Button variant="contained" aria-disabled={save.isPending} onClick={add}>
            Add {employees(valid.length)}
          </Button>
        </Box>
      )}
      {invalid.length > 0 && <Problems rows={invalid} />}
      {valid.length > 0 && <People rows={valid} />}
    </Page>
  )
}
