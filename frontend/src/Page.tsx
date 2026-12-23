import { Alert, Box, Link, Stack, Typography } from '@mui/material'
import { useEffect, type ReactNode } from 'react'
import { Link as RouterLink, useLocation } from 'react-router'
import type { PageState } from './employee'

interface Props {
  title: string
  message?: string
  children?: ReactNode
}

const HEADING = 'page-heading'

/** For when a button or link disappears, which would take the keyboard focus with it. */
export function focusHeading(id = HEADING) {
  document.getElementById(id)?.focus()
}

/** A page below the list or the insights: the way back, a heading, and a confirmation of the last change. */
export default function Page({ title, message, children }: Props) {
  const state = useLocation().state as PageState
  // The browser stores this, so it can hold anything. A bad search would crash the link.
  const from: unknown = state?.from
  const search = typeof from === 'string' && from.startsWith('?') ? from : ''
  useEffect(() => focusHeading(), [title])
  // Not when a message is cleared: that happens as a dialog opens and takes the focus.
  useEffect(() => {
    if (message) focusHeading()
  }, [message])

  return (
    <Stack spacing={2}>
      <Box>
        {/* Only the search comes from the state, so this never leads out of the app. */}
        <Link
          component={RouterLink}
          to={{ pathname: state?.insights ? '/insights' : '/', search }}
        >
          {state?.insights ? 'Back to insights' : 'Back to employees'}
        </Link>
      </Box>
      <Typography
        variant="h5"
        component="h2"
        id={HEADING}
        tabIndex={-1}
        sx={{ outline: 'none', overflowWrap: 'anywhere' }}
      >
        {title}
      </Typography>
      {/* Always there, so that screen readers notice when a message appears in it. */}
      <Box role="status">
        {message && (
          <Alert severity="success" role="none">
            {message}
          </Alert>
        )}
      </Box>
      {children}
    </Stack>
  )
}

export function NotFound() {
  return (
    <Page title="Not found">
      <Typography>There is no such page or employee.</Typography>
    </Page>
  )
}
