import { AppBar, Container, Toolbar, Typography } from '@mui/material'
import SystemStatus from './SystemStatus'

export default function App() {
  return (
    <>
      <AppBar position="static">
        <Toolbar>
          <Typography variant="h6" component="h1">
            ACME Salary Management
          </Typography>
        </Toolbar>
      </AppBar>
      <Container component="main" sx={{ py: 4 }}>
        <SystemStatus />
      </Container>
    </>
  )
}
