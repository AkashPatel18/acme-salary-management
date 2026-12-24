import {
  Alert,
  Box,
  Button,
  LinearProgress,
  Link,
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from '@mui/material'
import { useQuery, type UseQueryResult } from '@tanstack/react-query'
import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react'
import { Link as RouterLink, useLocation, useSearchParams } from 'react-router'
import { ApiError, useApi } from './api'
import { Filter, PeopleFilters } from './EmployeeFilters'
import { formatDate, formatMoney, type Money } from './format'
import PagedList, { type PageOf } from './PagedList'
import { focusHeading } from './Page'
import { useReference, type Reference } from './reference'

interface Summary {
  headcount: number
  total_payroll: Money
  rate_date: string
}

interface Breakdown {
  currency: string | null // null: there is no such country
  rate_date: string | null // null: nothing was converted
  items: {
    key: string
    name: string
    headcount: number
    minimum: Money
    median: Money
    average: Money
    maximum: Money
    total: Money
  }[]
}

interface Distribution {
  currency: string | null
  bands: { from: Money; to: Money; headcount: number }[]
}

interface Outlier {
  id: number
  code: string
  name: string
  country: string
  department: string
  title: string
  salary: Money
  median: Money
  percent_of_median: string
}

const TABLE = {
  whiteSpace: 'nowrap',
  fontVariantNumeric: 'tabular-nums', // digits of one width, so that amounts line up
  '& th, & td': { px: { xs: 1, sm: 1.25 } },
}

/** Loads one section with the filters in the address, and with choices of its own. */
function useInsight<T>(
  name: string,
  own: Record<string, string> = {},
  { enabled = true, page = '' } = {},
) {
  const api = useApi()
  const [searchParams] = useSearchParams()
  // Not the whole address: the next page of outliers must not load the totals again.
  const params = new URLSearchParams(own)
  for (const filter of ['country', 'department', 'title']) {
    const value = searchParams.get(filter)
    if (value) params.set(filter, value)
  }
  const choices = params.toString()
  if (page) params.set('page', page)
  return useQuery({
    queryKey: ['insights', name, choices, page],
    queryFn: () => api<T>(`/api/insights/${name}?${params}`),
    // Only the next page may show the last answer while it loads. After any other choice,
    // the old figures would stand under a filter that they do not belong to.
    placeholderData: (last, lastQuery) =>
      lastQuery?.queryKey[2] === choices ? last : undefined,
    retry: false,
    networkMode: 'always', // offline, fail at once instead of waiting without a word
    enabled,
  })
}

interface SectionProps<T> {
  id: string
  title: string
  insight: UseQueryResult<T>
  prompt?: string // shown instead, when there is something to choose first
  action?: ReactNode
  children: (data: T) => ReactNode
}

/** Shows its own progress and its own failure, so that the other sections still work. */
function Section<T>({ id, title, insight, prompt, action, children }: SectionProps<T>) {
  const box = useRef<HTMLDivElement>(null)
  const height = useRef(0)
  // While loading, the section stays as high as it was, so that the page does not jump.
  useLayoutEffect(() => {
    if (!box.current) return
    box.current.style.minHeight = insight.isLoading ? `${height.current}px` : ''
    if (!insight.isLoading) height.current = box.current.offsetHeight
  })

  function problem() {
    if (insight.error instanceof ApiError && insight.error.status === 422) {
      return (
        <Alert severity="error">
          This address has a filter, grouping or page that is not valid. Clear the filters.
        </Alert>
      )
    }
    function retry() {
      insight.refetch()
      focusHeading(id) // the button disappears, and would take the focus with it
    }
    return (
      <Alert severity="error" action={<Button onClick={retry}>Try again</Button>}>
        This section could not be loaded.
      </Alert>
    )
  }

  function content() {
    if (prompt) return <Typography>{prompt}</Typography>
    return (
      <>
        {insight.isError && problem()}
        {insight.data && children(insight.data)}
      </>
    )
  }

  return (
    <Paper component="section" variant="outlined" aria-labelledby={id} sx={{ p: { xs: 2, sm: 3 } }}>
      <Stack
        direction={{ xs: 'column', sm: 'row' }}
        spacing={2}
        sx={{ justifyContent: 'space-between' }}
      >
        <Typography id={id} variant="h6" component="h3" tabIndex={-1} sx={{ outline: 'none' }}>
          {title}
        </Typography>
        {action}
      </Stack>
      {/* The space is always there, so that the section does not jump. */}
      <Box sx={{ height: 4, my: 1 }}>
        {insight.isFetching && <LinearProgress aria-label={`Loading ${title.toLowerCase()}`} />}
      </Box>
      <div ref={box}>{content()}</div>
    </Paper>
  )
}

function Note({ children }: { children: ReactNode }) {
  return (
    <Typography variant="body2" color="textSecondary" sx={{ mb: 2 }}>
      {children}
    </Typography>
  )
}

function Totals() {
  const insight = useInsight<Summary>('summary')

  function figure(label: string, value: string) {
    return (
      <Box>
        <Typography color="textSecondary">{label}</Typography>
        <Typography
          sx={{
            fontSize: 'clamp(1.25rem, 6vw, 2rem)', // keeps the payroll on one line on a phone
            fontWeight: 600,
            letterSpacing: '-0.02em',
            fontVariantNumeric: 'tabular-nums',
            overflowWrap: 'anywhere',
          }}
        >
          {value}
        </Typography>
      </Box>
    )
  }

  return (
    <Section id="totals" title="Totals" insight={insight}>
      {({ headcount, total_payroll, rate_date }) => (
        <>
          {/* The payroll takes a line of its own when it does not fit beside the headcount. */}
          <Stack direction="row" sx={{ flexWrap: 'wrap', columnGap: 8, rowGap: 1, mb: 1 }}>
            {figure('Active employees', headcount.toLocaleString('en'))}
            {figure('Annual payroll', formatMoney(total_payroll))}
          </Stack>
          <Typography variant="body2" color="textSecondary">
            Payroll is converted to USD at fixed rates from {formatDate(rate_date)}.
          </Typography>
        </>
      )}
    </Section>
  )
}

const GROUPINGS = [
  { value: 'country', label: 'Country' },
  { value: 'department', label: 'Department' },
  { value: 'title', label: 'Job title' },
]

function PayBreakdown() {
  const [searchParams] = useSearchParams()
  const by = searchParams.get('by') ?? 'country'
  const insight = useInsight<Breakdown>('breakdown', { by })

  function table({ currency, rate_date, items }: Breakdown) {
    if (items.length === 0) return <Typography>No employees match.</Typography>
    return (
      <>
        <Note>
          {rate_date
            ? `Amounts are converted to ${currency} at fixed rates from ${formatDate(rate_date)}.`
            : `Amounts are in ${currency}, not converted.`}
        </Note>
        {/* The table scrolls sideways inside this box on a phone, so that the page does not. */}
        <TableContainer tabIndex={0} role="region" aria-label="Pay breakdown table">
          <Table size="small" sx={TABLE}>
            <TableHead>
              <TableRow>
                <TableCell>{GROUPINGS.find(({ value }) => value === by)?.label}</TableCell>
                {/* Typical pay comes first, to be in view on a phone. */}
                {['Median', 'Average', 'Minimum', 'Maximum', 'Headcount', 'Total'].map((label) => (
                  <TableCell key={label} align="right">
                    {label}
                  </TableCell>
                ))}
              </TableRow>
            </TableHead>
            <TableBody>
              {items.map((item) => (
                <TableRow key={item.key}>
                  <TableCell component="th" scope="row">
                    {item.name}
                  </TableCell>
                  <TableCell align="right">{formatMoney(item.median)}</TableCell>
                  <TableCell align="right">{formatMoney(item.average)}</TableCell>
                  <TableCell align="right">{formatMoney(item.minimum)}</TableCell>
                  <TableCell align="right">{formatMoney(item.maximum)}</TableCell>
                  <TableCell align="right">{item.headcount.toLocaleString('en')}</TableCell>
                  <TableCell align="right">{formatMoney(item.total)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      </>
    )
  }

  return (
    <Section
      id="pay-breakdown"
      title="Pay breakdown"
      insight={insight}
      action={<Filter label="Group by" name="by" options={GROUPINGS} />}
    >
      {table}
    </Section>
  )
}

function PayDistribution() {
  const [searchParams] = useSearchParams()
  const country = searchParams.get('country')
  const insight = useInsight<Distribution>('distribution', {}, { enabled: !!country })

  function bars({ bands }: Distribution) {
    if (bands.length === 0) return <Typography>No employees match.</Typography>
    const most = Math.max(...bands.map(({ headcount }) => headcount))
    return (
      <Stack component="ul" spacing={{ xs: 2, md: 1 }} sx={{ listStyle: 'none', p: 0, m: 0 }}>
        {bands.map(({ from, to, headcount }) => (
          <Box
            component="li"
            key={from.amount}
            sx={{
              display: 'grid',
              // On a phone, the bar has a line of its own below the text.
              gridTemplateColumns: { xs: '1fr auto', md: '22rem 6rem 1fr' },
              columnGap: 2,
              alignItems: { xs: 'end', md: 'center' },
              fontVariantNumeric: 'tabular-nums',
            }}
          >
            <Box component="span" sx={{ textAlign: { md: 'right' } }}>
              {formatMoney(from)} to under {formatMoney(to)}:{' '}
            </Box>
            <Box component="span" sx={{ textAlign: 'right' }}>
              {headcount.toLocaleString('en')} {headcount === 1 ? 'person' : 'people'}
            </Box>
            <Box
              sx={{
                gridColumn: { xs: '1 / -1', md: 'auto' },
                width: `${(headcount / most) * 100}%`,
                minWidth: headcount ? 2 : 0, // one person among thousands still shows
                height: { xs: 8, md: 16 },
                bgcolor: 'primary.main',
                borderRadius: '2px',
                forcedColorAdjust: 'none', // high contrast modes would remove the colour
              }}
            />
          </Box>
        ))}
      </Stack>
    )
  }

  return (
    <Section
      id="pay-distribution"
      title="Pay distribution"
      insight={insight}
      prompt={country ? undefined : 'Choose a country to see how pay is distributed.'}
    >
      {bars}
    </Section>
  )
}

const SIDES = [
  { value: '', label: 'All' },
  { value: 'below', label: 'Below the median' },
  { value: 'above', label: 'Above the median' },
]

function Outliers() {
  const [searchParams] = useSearchParams()
  const { search } = useLocation()
  const pay = searchParams.get('pay')
  const insight = useInsight<PageOf<Outlier>>('outliers', pay ? { pay } : {}, {
    page: searchParams.get('page') ?? '1',
  })

  function table(outliers: PageOf<Outlier>) {
    if (outliers.total === 0) return <Typography>No outliers to show.</Typography>
    return (
      <PagedList list={outliers} onFirstPage={() => focusHeading('outliers')}>
        <TableContainer tabIndex={0} role="region" aria-label="Outliers table">
          <Table size="small" sx={TABLE}>
            <TableHead>
              <TableRow>
                <TableCell>Name</TableCell>
                <TableCell align="right">Pay level</TableCell>
                <TableCell align="right">Salary</TableCell>
                <TableCell align="right">Median</TableCell>
                <TableCell>Job title</TableCell>
                <TableCell>Country</TableCell>
                <TableCell>Department</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {outliers.items.map((outlier) => (
                <TableRow key={outlier.id}>
                  <TableCell component="th" scope="row">
                    <Link
                      component={RouterLink}
                      to={`/employees/${outlier.id}`}
                      state={{ from: search, insights: true }}
                    >
                      {outlier.name}
                    </Link>
                  </TableCell>
                  <TableCell align="right">{outlier.percent_of_median}% of the median</TableCell>
                  <TableCell align="right">{formatMoney(outlier.salary)}</TableCell>
                  <TableCell align="right">{formatMoney(outlier.median)}</TableCell>
                  <TableCell>{outlier.title}</TableCell>
                  <TableCell>{outlier.country}</TableCell>
                  <TableCell>{outlier.department}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      </PagedList>
    )
  }

  return (
    <Section
      id="outliers"
      title="Outliers"
      insight={insight}
      action={<Filter label="Show" name="pay" options={SIDES} />}
    >
      {(outliers) => (
        <>
          {/* The rule itself is OUTLIER_RULE in backend/app/services/insights.py. */}
          <Note>
            Paid below 80% or above 120% of the median for the same job title and country, where
            there are at least 5 people to compare. These are people to look at, not mistakes.
          </Note>
          {table(outliers)}
        </>
      )}
    </Section>
  )
}

export default function Insights() {
  const [searchParams, setSearchParams] = useSearchParams()
  const reference = useReference()
  // The link that led here is on another page now, and so was the keyboard focus.
  useEffect(() => focusHeading('insights'), [])

  // The select boxes would show "All" for a value that is not among their options.
  function hasUnknownFilter({ countries, departments, titles }: Reference) {
    const known = {
      country: countries.map(({ code }) => code),
      department: departments.map(({ id }) => String(id)),
      title: titles.map(({ id }) => String(id)),
    }
    return Object.entries(known).some(([name, values]) => {
      const value = searchParams.get(name)
      return value && !values.includes(value)
    })
  }

  function clear() {
    setSearchParams({})
    focusHeading('insights') // the button disappears
  }
  function retry() {
    reference.refetch()
    focusHeading('insights')
  }

  return (
    <Stack spacing={3}>
      <Box>
        <Typography id="insights" variant="h5" component="h2" tabIndex={-1} sx={{ outline: 'none' }}>
          Insights
        </Typography>
        <Typography variant="body2" color="textSecondary">
          Annual gross pay of active employees whose salary has started.
        </Typography>
      </Box>
      <Box
        sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: '1fr 1fr', md: 'repeat(4, 1fr)' } }}
      >
        <PeopleFilters reference={reference.data} />
        {/* Also clears the page and the grouping, which can be invalid too. */}
        {searchParams.size > 0 && <Button onClick={clear}>Clear filters</Button>}
      </Box>
      {reference.isError && (
        <Alert severity="error" action={<Button onClick={retry}>Try again</Button>}>
          The filters could not be loaded.
        </Alert>
      )}
      {reference.data && hasUnknownFilter(reference.data) && (
        <Alert severity="error">
          This address has a filter that does not exist. Clear the filters.
        </Alert>
      )}
      <Totals />
      <PayBreakdown />
      <PayDistribution />
      <Outliers />
    </Stack>
  )
}
