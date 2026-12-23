import { Alert, CircularProgress, Stack, Typography } from '@mui/material'
import { useQuery } from '@tanstack/react-query'

async function checkHealth() {
  const response = await fetch('/api/health')
  if (!response.ok) throw new Error(`Health check returned ${response.status}`)
  return true
}

export default function SystemStatus() {
  // No retry: a failed health check is the answer, so show it straight away.
  const health = useQuery({ queryKey: ['health'], queryFn: checkHealth, retry: false })

  if (health.isPending) {
    return (
      <Stack direction="row" spacing={1} role="status">
        <CircularProgress size={20} aria-hidden />
        <Typography>Checking system status…</Typography>
      </Stack>
    )
  }
  if (health.isError) return <Alert severity="error">System unavailable</Alert>
  return <Alert severity="success">System online</Alert>
}
