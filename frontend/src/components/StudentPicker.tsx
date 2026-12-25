import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, qs } from '../api'

/** Pick a student: choose class and section to list its students (current academic year), then search inside it;
 * or just type a name, admission number or village to search the whole school. */
export function StudentPicker({ value, onChange, id }: { value?: number | null; onChange: (id: number | null) => void; id?: string }) {
  const st = useQuery({ queryKey: ['academics-current'], queryFn: () => api.get<any>('/api/academics/current') })
  const [grade, setGrade] = useState('')
  const [section, setSection] = useState('')
  const [q, setQ] = useState('')
  const sections = (st.data?.sections || []).filter((x: any) => !grade || String(x.grade_id) === grade)
  const list = useQuery({
    queryKey: ['student-pick', section, q], enabled: !!section || q.trim().length >= 2,
    queryFn: () => api.get<any>('/api/students/records' + qs({ q: q.trim() || undefined, section_id: section || undefined, status: 'active',
                                                                sort: section ? 'roll_number' : 'first_name', page_size: section ? 100 : 15 })),
  })
  const chosen = useQuery({ queryKey: ['student-one', value], enabled: !!value, queryFn: () => api.get<any>(`/api/students/records/${value}`) })
  return (
    <div className="space-y-2" id={id}>
      {value && chosen.data && (
        <div className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm">
          <span><b>{chosen.data.full_name}</b> · {chosen.data.admission_number} · {chosen.data.section_label}</span>
          <button type="button" className="text-xs text-slate-500 underline" onClick={() => onChange(null)}>Change</button>
        </div>
      )}
      {!value && <>
        <div className="grid grid-cols-2 gap-2">
          <select className="input" aria-label="Class" value={grade} onChange={e => { setGrade(e.target.value); setSection('') }}>
            <option value="">All classes</option>{(st.data?.grades || []).map((g: any) => <option key={g.id} value={g.id}>{g.name}</option>)}
          </select>
          <select className="input" aria-label="Section" value={section} onChange={e => setSection(e.target.value)}>
            <option value="">{grade ? 'Pick a section' : 'All sections'}</option>{sections.map((x: any) => <option key={x.id} value={x.id}>{x.label}</option>)}
          </select>
        </div>
        <input className="input" placeholder={section ? 'Search in this section…' : 'Type a name, admission no or village…'} value={q} onChange={e => setQ(e.target.value)} />
        {(section || q.trim().length >= 2) && (
          <ul className="max-h-56 divide-y overflow-y-auto rounded-lg border border-slate-200">
            {list.isLoading && <li className="p-2 text-sm text-slate-500">Loading…</li>}
            {list.data?.items?.length === 0 && <li className="p-2 text-sm text-slate-500">No student found</li>}
            {list.data?.items?.map((s: any) => (
              <li key={s.id}><button type="button" className="w-full px-3 py-2 text-left text-sm hover:bg-slate-50" onClick={() => onChange(s.id)}>
                {section && s.roll_number ? <span className="mr-1 text-slate-400">{s.roll_number}.</span> : null}{s.full_name}
                <span className="text-slate-500"> · {s.admission_number} · {s.section_label}</span></button></li>
            ))}
          </ul>
        )}
      </>}
    </div>
  )
}
