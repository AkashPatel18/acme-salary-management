import { Box, TextField } from '@mui/material'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import type { Reference } from './reference'
import { withParam } from './searchParams'

/** Shows the search in the address, and changes it once the user stops typing. */
function SearchBox() {
  const [searchParams, setSearchParams] = useSearchParams()
  const searched = searchParams.get('q') ?? ''
  const [typed, setTyped] = useState<string | null>(null) // null: nothing left to send
  if (typed === searched) setTyped(null)

  useEffect(() => {
    if (typed === null) return
    const timer = setTimeout(() => setSearchParams(withParam(searchParams, 'q', typed)), 300)
    return () => clearTimeout(timer)
  }, [typed, searchParams, setSearchParams])

  // Back and Forward show another search, so forget one that was not sent yet.
  useEffect(() => {
    const forget = () => setTyped(null)
    window.addEventListener('popstate', forget)
    return () => window.removeEventListener('popstate', forget)
  }, [])

  return (
    <TextField
      label="Search by name or code"
      type="search"
      size="small"
      value={typed ?? searched}
      onChange={(event) => setTyped(event.target.value)}
    />
  )
}

interface FilterProps {
  label: string
  name: string
  options: { value: string | number; label: string }[]
}

/** The address holds the choice. Without one, the first option applies. */
export function Filter({ label, name, options }: FilterProps) {
  const [searchParams, setSearchParams] = useSearchParams()

  return (
    <TextField
      select
      id={`filter-${name}`} // connects the label to the box
      label={label}
      size="small"
      value={searchParams.get(name) ?? options[0].value}
      onChange={(event) => setSearchParams(withParam(searchParams, name, event.target.value))}
      slotProps={{ select: { native: true }, inputLabel: { shrink: true } }}
    >
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </TextField>
  )
}

const ALL = { value: '', label: 'All' }

function choices(rows: { id: number; name: string }[] = []) {
  return [ALL, ...rows.map((row) => ({ value: row.id, label: row.name }))]
}

/** Who the list and the insights are about. */
export function PeopleFilters({ reference }: { reference?: Reference }) {
  const countries = reference?.countries ?? []

  return (
    <>
      <Filter
        label="Country"
        name="country"
        options={[ALL, ...countries.map(({ code, name }) => ({ value: code, label: name }))]}
      />
      <Filter label="Department" name="department" options={choices(reference?.departments)} />
      <Filter label="Job title" name="title" options={choices(reference?.titles)} />
    </>
  )
}

export default function EmployeeFilters({ reference }: { reference?: Reference }) {
  return (
    <Box
      sx={{
        display: 'grid',
        gap: 2,
        gridTemplateColumns: { xs: '1fr 1fr', md: '2fr 1fr 1fr 1fr 1fr' },
        '& > :first-of-type': { gridColumn: { xs: '1 / -1', md: 'auto' } },
      }}
    >
      <SearchBox />
      <PeopleFilters reference={reference} />
      <Filter
        label="Status"
        name="status"
        options={[
          { value: '', label: 'Active' },
          { value: 'inactive', label: 'Inactive' },
          { value: 'all', label: 'All' },
        ]}
      />
    </Box>
  )
}
