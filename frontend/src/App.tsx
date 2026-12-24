import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Container,
  SvgIcon,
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
      <Typography
        variant="body2"
        color="textSecondary"
        noWrap
        sx={{ display: { xs: 'none', md: 'block' }, mt: 'auto', px: 1 }}
      >
        {email}
      </Typography>
      <Button
        color="inherit"
        sx={{ whiteSpace: 'nowrap', flexShrink: 0, px: 1, justifyContent: 'flex-start' }}
        onClick={() => logout.mutate()}
      >
        Sign out
      </Button>
    </>
  )
}

const PEOPLE = 'M8 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm-5.5 6a5.5 5.5 0 0 1 11 0Z'
const BARS = 'M2 9h3v5H2ZM6.5 5h3v9h-3ZM11 2h3v12h-3Z'

function Navigation() {
  const link = (to: string, label: string, icon: string) => (
    <Button
      component={NavLink} // sets aria-current on the link to the current page
      to={to}
      startIcon={
        <SvgIcon viewBox="0 0 16 16" sx={{ '&&': { fontSize: 14 } }}>
          <path d={icon} />
        </SvgIcon>
      }
      sx={{
        color: 'text.secondary',
        justifyContent: 'flex-start',
        px: 1,
        '&[aria-current]': { color: 'text.primary', bgcolor: 'action.selected' },
      }}
    >
      {label}
    </Button>
  )
  return (
    // On a phone, this takes a second line below the title and the button to sign out.
    <Box
      component="nav"
      aria-label="Main"
      sx={{
        display: 'flex',
        flexDirection: { md: 'column' },
        gap: 0.5,
        order: { xs: 1, sm: 0 },
        width: { xs: '100%', sm: 'auto' },
        flexGrow: { sm: 1, md: 0 },
      }}
    >
      {link('/', 'Employees', PEOPLE)}
      {link('/insights', 'Insights', BARS)}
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
      {/* A bar at the top on a phone or a small tablet, and at the side on a larger screen. */}
      <Box sx={{ display: { md: me.data ? 'flex' : 'block' } }}>
        <Box
          component="header"
          sx={{
            display: 'flex',
            flexWrap: { xs: 'wrap', sm: 'nowrap' },
            alignItems: 'center',
            gap: 1,
            p: 1.5,
            ...(me.data
              ? {
                  bgcolor: 'light-dark(#f7f8f9, #0a0b0c)',
                  borderBottom: { xs: 1, md: 0 },
                  borderRight: { md: 1 },
                  '&&': { borderColor: 'divider' },
                  flexDirection: { md: 'column' },
                  alignItems: { xs: 'center', md: 'stretch' },
                  width: { md: 232 },
                  height: { md: '100vh' },
                  position: { md: 'sticky' },
                  top: 0,
                  flexShrink: 0,
                }
              : { justifyContent: 'center', pt: '14vh' }),
          }}
        >
          <Typography
            variant="h6"
            component="h1"
            noWrap
            sx={{ fontSize: '0.875rem', flex: { xs: me.data ? 1 : 'none', sm: 'none' }, px: 1, py: 0.5, mb: { md: 1 } }}
          >
            ACME Salary Management
          </Typography>
          {me.data && <Navigation />}
          {me.data && <Account email={me.data.email} />}
        </Box>
        <Container component="main" sx={{ py: { xs: 3, md: 4 }, minWidth: 0 }}>
          {content()}
        </Container>
      </Box>
    </BrowserRouter>
  )
}
