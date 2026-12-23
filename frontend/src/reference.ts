import { useQuery } from '@tanstack/react-query'
import { useApi } from './api'

export interface Reference {
  countries: { code: string; name: string; currency: string }[]
  departments: { id: number; name: string }[]
  titles: { id: number; name: string }[]
  currencies: { code: string; minor_units: number; usd_rate: string; rate_date: string }[]
}

export function useReference() {
  const api = useApi()
  return useQuery({
    queryKey: ['reference'],
    queryFn: () => api<Reference>('/api/reference'),
    staleTime: Infinity,
    retry: false,
  })
}
