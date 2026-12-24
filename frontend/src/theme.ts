import { createTheme } from '@mui/material/styles'

/** The look of the whole app: compact, quiet greys, thin lines and one accent colour. It
 * follows the light or dark setting of the computer. */
const theme = createTheme({
  cssVariables: true,
  colorSchemes: {
    light: {
      palette: {
        primary: { main: '#5058c0' },
        background: { default: '#ffffff', paper: '#ffffff' },
        text: { primary: '#1b1c1f', secondary: '#62666d' },
        divider: '#e6e7ea',
      },
    },
    dark: {
      palette: {
        primary: { main: '#9da4f8' },
        background: { default: '#101113', paper: '#17181b' },
        text: { primary: '#f0f1f3', secondary: '#9a9fa8' },
        divider: '#292b30',
      },
    },
  },
  shape: { borderRadius: 6 },
  typography: {
    fontFamily: '"Inter Variable", system-ui, sans-serif',
    h5: { fontSize: '1.25rem', fontWeight: 600, letterSpacing: '-0.012em' },
    h6: { fontSize: '0.9375rem', fontWeight: 600, letterSpacing: '-0.006em' },
    body1: { fontSize: '0.875rem' },
    body2: { fontSize: '0.8125rem' },
    button: { fontSize: '0.8125rem', fontWeight: 500, textTransform: 'none' },
  },
  components: {
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        root: { padding: '5px 12px' },
        outlined: ({ theme }) => ({
          color: theme.vars.palette.text.primary,
          borderColor: theme.vars.palette.divider,
        }),
        contained: ({ theme }) => theme.applyStyles('dark', { color: '#ffffff', backgroundColor: '#5e6ad2' }),
      },
    },
    MuiTextField: { defaultProps: { size: 'small' } },
    MuiInputBase: {
      styleOverrides: {
        // A phone zooms in on a field with smaller text.
        root: { fontSize: '0.875rem', '@media (pointer: coarse)': { fontSize: '1rem' } },
      },
    },
    MuiOutlinedInput: {
      styleOverrides: {
        // Darker than other lines: a field must be easy to find, at a contrast of 3 to 1.
        notchedOutline: ({ theme }) => ({
          borderColor: '#8c9098',
          ...theme.applyStyles('dark', { borderColor: '#666b75' }),
        }),
      },
    },
    MuiLink: { defaultProps: { underline: 'hover' } },
    MuiTableCell: {
      styleOverrides: {
        root: ({ theme }) => ({
          fontSize: '0.8125rem',
          borderColor: theme.vars.palette.divider,
          fontVariantNumeric: 'tabular-nums',
          // Names look like names, not like a column of blue links.
          '& a': { color: 'inherit', fontWeight: 500 },
        }),
        head: ({ theme }) => ({
          fontSize: '0.75rem',
          fontWeight: 500,
          color: theme.vars.palette.text.secondary,
        }),
        sizeSmall: { paddingTop: 9, paddingBottom: 9 },
      },
    },
    MuiTableBody: {
      styleOverrides: {
        root: ({ theme }) => ({ '& tr:hover': { backgroundColor: theme.vars.palette.action.hover } }),
      },
    },
    MuiDialog: {
      styleOverrides: {
        paper: ({ theme }) => ({ border: `1px solid ${theme.vars.palette.divider}`, borderRadius: 10, backgroundImage: 'none' }),
      },
    },
    MuiDialogTitle: { styleOverrides: { root: { fontSize: '1rem', fontWeight: 600 } } },
  },
})

export default theme
