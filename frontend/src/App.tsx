import {
  Alert,
  AppBar,
  Button,
  CircularProgress,
  Container,
  Toolbar,
  Typography,
} from '@mui/material'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BrowserRouter, Route, Routes } from 'react-router'
import AddEmployee from './AddEmployee'
import { endSession, ME, useApi } from './api'
import EmployeeList from './EmployeeList'
import EmployeePage from './EmployeePage'
import LoginForm from './LoginForm'
import { NotFound } from './Page'

function Account({ email }: { email: string }) {
  const api = useApi()
  const queryClient = useQueryClient()
  const logout = useMutation({
    // A late answer to "who is signed in" must not undo signing out.
    onMutate: () => queryClient.cancelQueries({ queryKey: ME }),
    mutationFn: () => api('/api/auth/logout', { method: 'POST' }),
    onSuccess: () => endSession(queryClient),
  })

  return (
    <>
      {logout.isError && (
        <Typography role="alert">Could not sign out. Try again.</Typography>
      )}
      {/* There is no room for the email on a phone. */}
      <Typography sx={{ display: { xs: 'none', sm: 'block' } }}>{email}</Typography>
      <Button color="inherit" sx={{ whiteSpace: 'nowrap', flexShrink: 0 }} onClick={() => logout.mutate()}>
        Sign out
      </Button>
    </>
  )
}

export default function App() {
  const api = useApi()
  // Checked again whenever the user comes back to the tab.
  const me = useQuery({
    queryKey: ME,
    queryFn: () => api<{ email: string } | null>('/api/auth/me'),
    retry: false,
  })

  function content() {
    if (me.data) {
      return (
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<EmployeeList />} />
            <Route path="/employees/new" element={<AddEmployee />} />
            <Route path="/employees/:id" element={<EmployeePage />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </BrowserRouter>
      )
    }
    if (me.data === null) return <LoginForm />
    if (me.isError) {
      return <Alert severity="error">The server could not be reached. Reload to try again.</Alert>
    }
    return <CircularProgress aria-label="Loading" />
  }

  return (
    <>
      <AppBar position="static">
        <Toolbar sx={{ gap: 2 }}>
          <Typography variant="h6" component="h1" noWrap sx={{ flexGrow: 1 }}>
            ACME Salary Management
          </Typography>
          {me.data && <Account email={me.data.email} />}
        </Toolbar>
      </AppBar>
      <Container component="main" sx={{ py: 4 }}>
        {content()}
      </Container>
    </>
  )
}
