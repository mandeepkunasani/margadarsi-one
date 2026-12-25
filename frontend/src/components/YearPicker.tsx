import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../api'

/** Academic year chosen on a page: opens on the current year; the list comes from the Academic years page. */
export function useYear() {
  const q = useQuery({ queryKey: ['academics-current'], queryFn: () => api.get<any>('/api/academics/current') })
  const [picked, setPicked] = useState<string>('')
  const years: any[] = q.data?.years || []
  const year = picked || String(q.data?.year?.id ?? '')
  return { year, setYear: setPicked, years, ready: !q.isLoading }
}

export function YearPicker({ y, onChange, className = 'input w-40' }: { y: ReturnType<typeof useYear>; onChange?: () => void; className?: string }) {
  if (!y.years.length) return null
  return (
    <select className={className} aria-label="Academic year" value={y.year} onChange={e => { y.setYear(e.target.value); onChange?.() }}>
      {y.years.map(x => <option key={x.id} value={x.id}>{x.name}{x.is_current ? ' (current)' : ''}</option>)}
    </select>
  )
}
