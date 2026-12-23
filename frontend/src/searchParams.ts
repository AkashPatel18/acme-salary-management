/** The address with one value changed. Anything but a new page starts again at page 1. */
export function withParam(current: URLSearchParams, name: string, value: string) {
  const next = new URLSearchParams(current)
  if (value) next.set(name, value)
  else next.delete(name)
  if (name !== 'page') next.delete('page')
  return next
}
