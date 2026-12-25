import { useQuery } from '@tanstack/react-query'
import { api } from '../api'
import { useStructure } from '../pages/Academic'

/** Classes and sections for fee pages: an accounts assistant gets only the classes on their desk; everyone else gets all. */
export function useDeskStructure() {
  const st = useStructure()
  const desk = useQuery({ queryKey: ['my-desk'], queryFn: () => api.get<any>('/api/fees/my-desk'), staleTime: 300_000 })
  const only: number[] | null = desk.data?.grade_ids ?? null
  const ok = (gid: number) => only === null || only.includes(gid)
  const data = st.data ? { ...st.data, grades: (st.data.grades || []).filter((g: any) => ok(g.id)), sections: (st.data.sections || []).filter((x: any) => ok(x.grade_id)) } : st.data
  return { ...st, data, deskOnly: only !== null }
}
