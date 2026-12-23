import {
  Alert,
  AppBar,
  Box,
  Button,
  CircularProgress,
  Container,
  Toolbar,
  Typography,
} from '@mui/material'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BrowserRouter, NavLink, Route, Routes } from 'react-router'
import AddEmployee from './AddEmployee'
import { endSession, ME, useApi } from './api'
import EmployeeList from './EmployeeList'
import EmployeePage from './EmployeePage'
import ImportEmployees from './ImportEmployees'
import Insights from './Insights'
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
      {/* There is no room for the email on a phone or a small tablet. */}
      <Typography sx={{ display: { xs: 'none', md: 'block' } }}>{email}</Typography>
      <Button color="inherit" sx={{ whiteSpace: 'nowrap', flexShrink: 0 }} onClick={() => logout.mutate()}>
        Sign out
      </Button>
    </>
  )
}

function Navigation() {
  const link = (to: string, label: string) => (
    <Button
      component={NavLink} // sets aria-current on the link to the current page
      to={to}
      color="inherit"
      sx={{ borderRadius: 0, '&[aria-current]': { boxShadow: 'inset 0 -2px' } }}
    >
      {label}
    </Button>
  )
  return (
    // On a phone, this takes a second line below the title and the button to sign out.
    <Box
      component="nav"
      aria-label="Main"
      sx={{ order: { xs: 1, sm: 0 }, width: { xs: '100%', sm: 'auto' }, flexGrow: 1 }}
    >
      {link('/', 'Employees')}
      {link('/insights', 'Insights')}
    </Box>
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
        <Routes>
          <Route path="/" element={<EmployeeList />} />
          <Route path="/insights" element={<Insights />} />
          <Route path="/employees/new" element={<AddEmployee />} />
          <Route path="/employees/import" element={<ImportEmployees />} />
          <Route path="/employees/:id" element={<EmployeePage />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      )
    }
    if (me.data === null) return <LoginForm />
    if (me.isError) {
      return <Alert severity="error">The server could not be reached. Reload to try again.</Alert>
    }
    return <CircularProgress aria-label="Loading" />
  }

  return (
    <BrowserRouter>
      <AppBar position="static">
        <Toolbar sx={{ columnGap: 2, flexWrap: { xs: 'wrap', sm: 'nowrap' } }}>
          <Typography variant="h6" component="h1" noWrap sx={{ flex: { xs: 1, sm: 'none' }, fontSize: { xs: '1.1rem', sm: '1.25rem' } }}>
            ACME Salary Management
          </Typography>
          {me.data && <Navigation />}
          {me.data && <Account email={me.data.email} />}
        </Toolbar>
      </AppBar>
      <Container component="main" sx={{ py: 4 }}>
        {content()}
      </Container>
    </BrowserRouter>
  )
}
