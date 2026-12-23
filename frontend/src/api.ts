import { useQueryClient, type QueryClient } from '@tanstack/react-query'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number) {
    super(`The API answered ${status}`)
    this.status = status
  }
}

/** Who is signed in. `null` means nobody, which makes App show the login form. */
export const ME = ['me']

/** Go back to the login form and forget everything that was loaded. */
export function endSession(queryClient: QueryClient) {
  // Not queryClient.clear(): App would keep watching a removed query and never update.
  queryClient.setQueryData(ME, null)
  queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== ME[0] })
}

/** Every request except the health check goes through this, so a 401 is handled once. */
export function useApi() {
  const queryClient = useQueryClient()

  return async function api<T>(path: string, init?: RequestInit): Promise<T> {
    const response = await fetch(path, {
      headers: { 'Content-Type': 'application/json' },
      ...init,
    })
    if (response.status === 401) endSession(queryClient)
    if (!response.ok) throw new ApiError(response.status)
    return response.status === 204 ? (undefined as T) : response.json()
  }
}
