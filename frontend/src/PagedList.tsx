import { Alert, Button, TablePagination } from '@mui/material'
import type { ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import { withParam } from './searchParams'

/** One page of a longer list, as the API sends it. */
export interface PageOf<Item> {
  items: Item[]
  total: number
  page: number
  page_size: number
}

interface Props {
  list: PageOf<unknown>
  onFirstPage: () => void // the button disappears, so move the keyboard focus
  children: ReactNode // the items
}

/** The items with buttons to the other pages. The address holds the page number. */
export default function PagedList({ list, onFirstPage, children }: Props) {
  const [searchParams, setSearchParams] = useSearchParams()
  const goTo = (page: string) => setSearchParams(withParam(searchParams, 'page', page))

  if (list.items.length === 0) {
    function toFirstPage() {
      goTo('')
      onFirstPage()
    }
    return (
      <Alert severity="info" action={<Button onClick={toFirstPage}>First page</Button>}>
        There is nobody on this page.
      </Alert>
    )
  }
  const lastPage = Math.ceil(list.total / list.page_size)
  const page = Math.min(Number(searchParams.get('page') ?? 1), lastPage)
  return (
    <>
      {children}
      <TablePagination
        component="div"
        count={list.total}
        page={page - 1} // MUI counts pages from 0
        rowsPerPage={list.page_size}
        rowsPerPageOptions={[]}
        showFirstButton
        showLastButton
        onPageChange={(_, next) => goTo(String(next + 1))}
      />
    </>
  )
}
