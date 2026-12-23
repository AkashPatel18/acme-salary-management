import { Alert, Box, Link, Stack, Typography } from '@mui/material'
import { useEffect, useRef, type ReactNode } from 'react'
import { Link as RouterLink, useLocation } from 'react-router'
import type { PageState } from './employee'

interface Props {
  title: string
  message?: string
  children?: ReactNode
}

/** A page below the list: the way back, a heading, and a confirmation of the last change. */
export default function Page({ title, message, children }: Props) {
  const state = useLocation().state as PageState
  const heading = useRef<HTMLHeadingElement>(null)
  // The link or button that led here is gone, and would take the keyboard focus with it.
  useEffect(() => heading.current?.focus(), [title, message])

  return (
    <Stack spacing={2}>
      <Box>
        <Link component={RouterLink} to={`/${state?.from ?? ''}`}>
          Back to employees
        </Link>
      </Box>
      <Typography
        variant="h5"
        component="h2"
        ref={heading}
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
