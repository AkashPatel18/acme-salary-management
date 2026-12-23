import { Alert, Button, Stack, TextField } from '@mui/material'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError, ME, useApi } from './api'

function explain(error: Error) {
  const status = error instanceof ApiError ? error.status : undefined
  if (status === 401) return 'Email or password is incorrect.'
  if (status === 429) return 'Too many attempts. Try again in a minute.'
  return 'The server could not be reached or something went wrong. Try again.'
}

export default function LoginForm() {
  const api = useApi()
  const queryClient = useQueryClient()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const login = useMutation({
    // Reads the state instead of taking arguments, which the mutation cache would keep.
    mutationFn: () =>
      api('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      }),
    onSuccess: (user) => queryClient.setQueryData(ME, user),
  })

  return (
    <Stack
      component="form"
      spacing={2}
      sx={{ maxWidth: 360, mx: 'auto' }}
      onSubmit={(event) => {
        event.preventDefault()
        if (!login.isPending) login.mutate()
      }}
    >
      {login.isError && <Alert severity="error">{explain(login.error)}</Alert>}
      <TextField
        label="Email"
        type="email"
        autoComplete="username"
        required
        value={email}
        onChange={(event) => setEmail(event.target.value)}
      />
      <TextField
        label="Password"
        type="password"
        autoComplete="current-password"
        required
        value={password}
        onChange={(event) => setPassword(event.target.value)}
      />
      {/* Not `disabled`, which would lose the keyboard focus. */}
      <Button type="submit" variant="contained" aria-disabled={login.isPending}>
        Sign in
      </Button>
    </Stack>
  )
}
