import { useQuery, useQueryClient } from '@tanstack/react-query'
import { StudentPicker } from './StudentPicker'
import { ReactNode, useEffect, useMemo, useState } from 'react'
import { api, download, fmtDate, inr, qs } from '../api'
import { useAuth } from '../auth'
import { Badge, Empty, ErrorBox, Field, Modal, PageHeader, Pagination, Spinner, useConfirm, useToast } from './ui'

export type FieldDef = {
  name: string; label: string
  compact?: boolean  // a student field shown as a plain dropdown (filters)
  type?: 'text' | 'number' | 'date' | 'time' | 'textarea' | 'select' | 'bool' | 'ref' | 'refs' | 'json' | 'email' | 'tel' | 'checks' | 'password'
  options?: [string, string][]
  ref?: { url: string; label: (r: any) => string }
  required?: boolean; hint?: string; full?: boolean; editOnly?: boolean; createOnly?: boolean; default?: any
}
export type ColDef = { key: string; label: string; type?: 'date' | 'money' | 'badge' | 'bool' | 'datetime'; render?: (r: any) => ReactNode }
export type ResourceDef = {
  title: string; endpoint: string; subtitle?: string; module: string
  columns: ColDef[]; fields: FieldDef[]; filters?: FieldDef[]
  rowActions?: (row: any, refresh: () => void) => ReactNode
  headerActions?: (refresh: () => void) => ReactNode
  canCreate?: boolean; canEdit?: boolean; canArchive?: boolean; pageSize?: number; sort?: string
}

export function useRefOptions(url?: string, label?: (r: any) => string) {
  const q = useQuery({ queryKey: ['ref', url], queryFn: () => api.get(url!), enabled: !!url, staleTime: 60_000 })
  return useMemo(() => {
    const raw = q.data?.items ?? q.data ?? []
    return (Array.isArray(raw) ? raw : []).map((r: any) => [String(r.id), label ? label(r) : r.name ?? String(r.id)] as [string, string])
  }, [q.data, label])
}

function cell(row: any, c: ColDef): ReactNode {
  if (c.render) return c.render(row)
  const v = row[c.key]
  if (c.type === 'date') return fmtDate(v)
  if (c.type === 'datetime') return v ? new Date(v).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }) : '—'
  if (c.type === 'money') return inr(v)
  if (c.type === 'badge') return <Badge value={v} />
  if (c.type === 'bool') return v ? '✓' : '—'
  if (Array.isArray(v)) return v.length ? v.join(', ') : '—'
  return v === null || v === undefined || v === '' ? '—' : String(v)
}

export function FieldInput({ f, value, onChange }: { f: FieldDef; value: any; onChange: (v: any) => void }) {
  const opts = useRefOptions(f.type === 'ref' || f.type === 'refs' ? f.ref?.url : undefined, f.ref?.label)
  const common = { id: f.name, 'aria-label': f.label }
  switch (f.type) {
    case 'textarea':
      return <textarea {...common} className="input" rows={3} value={value ?? ''} onChange={e => onChange(e.target.value)} />
    case 'bool':
      return (
        <label className="flex items-center gap-2 pt-2 text-sm">
          <input type="checkbox" className="h-4 w-4" checked={!!value} onChange={e => onChange(e.target.checked)} /> Yes
        </label>
      )
    case 'select':
      return (
        <select {...common} className="input" value={value ?? ''} onChange={e => onChange(e.target.value || null)}>
          <option value="">— Select —</option>
          {f.options!.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      )
    case 'ref':
      // students: class and section, then search (2,000 names are too many for one dropdown)
      if (f.ref?.url.startsWith('/api/students/records') && !f.compact) return <StudentPicker id={f.name} value={value} onChange={onChange} />
      return (
        <select {...common} className="input" value={value ?? ''} onChange={e => onChange(e.target.value ? Number(e.target.value) : null)}>
          <option value="">— Select —</option>
          {opts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      )
    case 'refs':
      return (
        <select {...common} multiple className="input h-28" value={(value || []).map(String)}
          onChange={e => onChange(Array.from(e.target.selectedOptions).map(o => Number(o.value)))}>
          {opts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      )
    case 'checks':
      return (
        <div className="grid grid-cols-2 gap-1.5 rounded-lg border border-slate-200 p-3 sm:grid-cols-3" role="group" aria-label={f.label}>
          {f.options!.map(([v, l]) => (
            <label key={v} className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="h-4 w-4" checked={(value || []).includes(v)}
                onChange={e => onChange(e.target.checked ? [...(value || []), v] : (value || []).filter((x: string) => x !== v))} /> {l}
            </label>
          ))}
        </div>
      )
    case 'json':
      return <textarea {...common} className="input font-mono text-xs" rows={4} value={typeof value === 'string' ? value : JSON.stringify(value ?? [], null, 1)}
        onChange={e => onChange(e.target.value)} />
    case 'number':
      return <input {...common} type="number" step="any" className="input" value={value ?? ''} onChange={e => onChange(e.target.value === '' ? null : Number(e.target.value))} />
    default:
      return <input {...common} type={f.type || 'text'} className="input" value={value ?? ''} onChange={e => onChange(e.target.value)} />
  }
}

export function RecordForm({ fields, initial, onSubmit, submitText = 'Save', isEdit, onChange }: {
  fields: FieldDef[]; initial: any; onSubmit: (data: any) => Promise<void>; submitText?: string; isEdit?: boolean; onChange?: (data: any) => void
}) {
  const [data, setData] = useState<any>(initial)
  useEffect(() => { onChange?.(data) }, [data])
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [formError, setFormError] = useState('')
  const visible = fields.filter(f => !(isEdit && f.createOnly) && !(!isEdit && f.editOnly))
  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    const errs: Record<string, string> = {}
    const out: any = {}
    for (const f of visible) {
      let v = data[f.name]
      if (f.required && (v === undefined || v === null || v === '' || (Array.isArray(v) && !v.length))) errs[f.name] = 'Required'
      if (f.type === 'json' && typeof v === 'string') {
        try { v = v.trim() ? JSON.parse(v) : [] } catch { errs[f.name] = 'Invalid JSON' }
      }
      if (f.type === 'email' && v && !/^\S+@\S+\.\S+$/.test(v)) errs[f.name] = 'Invalid email'
      if (f.type === 'tel' && v && !/^[6-9]\d{9}$/.test(v)) errs[f.name] = '10-digit mobile number'
      if (f.type === 'time' && v && v.length === 5) v = v + ':00'
      // empty text stays "" on edit (clears the field); empty number/date/choice becomes null
      const textual = !f.type || ['text', 'textarea', 'email', 'tel'].includes(f.type)
      if (v === '' && !f.required) v = isEdit ? (textual ? '' : null) : undefined
      if (v !== undefined) out[f.name] = v
    }
    setErrors(errs)
    if (Object.keys(errs).length) return
    setBusy(true); setFormError('')
    try { await onSubmit(out) } catch (e: any) { setFormError(e.message) } finally { setBusy(false) }
  }
  return (
    <form onSubmit={submit} noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        {visible.map(f => (
          <div key={f.name} className={f.full || f.type === 'textarea' || f.type === 'json' || f.type === 'checks' ? 'sm:col-span-2' : ''}>
            <Field label={f.label} error={errors[f.name]} hint={f.hint} required={f.required}>
              <FieldInput f={f} value={data[f.name]} onChange={v => setData((d: any) => ({ ...d, [f.name]: v }))} />
            </Field>
          </div>
        ))}
      </div>
      {formError && <div className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">{formError}</div>}
      <div className="mt-5 flex justify-end"><button className="btn-primary" disabled={busy}>{busy ? 'Saving…' : submitText}</button></div>
    </form>
  )
}

export default function ResourcePage({ def }: { def: ResourceDef }) {
  const { can } = useAuth()
  const toast = useToast()
  const confirm = useConfirm()
  const qc = useQueryClient()
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [debounced, setDebounced] = useState('')
  const [filters, setFilters] = useState<Record<string, any>>({})
  // A filter with default 'current_year' opens on the current academic year; the user can switch to any other year.
  const yearFilter = def.filters?.find(f => f.default === 'current_year')
  const cur = useQuery({ queryKey: ['academics-current'], queryFn: () => api.get<any>('/api/academics/current'), enabled: !!yearFilter })
  useEffect(() => {
    if (yearFilter && cur.data?.year?.id && filters[yearFilter.name] === undefined) setFilters(x => ({ ...x, [yearFilter.name]: cur.data.year.id }))
  }, [cur.data])  // eslint-disable-line react-hooks/exhaustive-deps
  const [archived, setArchived] = useState(false)
  const [editing, setEditing] = useState<any | null>(null)
  const [history, setHistory] = useState<any[] | null>(null)
  const pageSize = def.pageSize || 25
  useEffect(() => { const t = setTimeout(() => { setDebounced(q); setPage(1) }, 300); return () => clearTimeout(t) }, [q])
  const params = { q: debounced, page, page_size: pageSize, include_archived: archived || undefined, sort: def.sort, ...filters }
  const key = [def.endpoint, params]
  const waiting = !!yearFilter && filters[yearFilter.name] === undefined && cur.isLoading
  const list = useQuery({ queryKey: key, queryFn: () => api.get(def.endpoint + qs(params)), enabled: !waiting })
  const refresh = () => qc.invalidateQueries({ queryKey: [def.endpoint] })
  const writable = can(`${def.module}:write`)

  const save = async (data: any) => {
    if (editing?.id) await api.patch(`${def.endpoint}/${editing.id}`, data)
    else await api.post(def.endpoint, data)
    toast('success', editing?.id ? 'Saved' : 'Created')
    setEditing(null)
    refresh()
    qc.invalidateQueries({ queryKey: ['ref'] })
  }
  const archive = async (row: any) => {
    const reason = await confirm({ title: 'Archive record', message: 'The record is kept for history and can be restored later.', confirmText: 'Archive', danger: true, reason: true })
    if (!reason) return
    try { await api.del(`${def.endpoint}/${row.id}${qs({ reason })}`); toast('success', 'Archived'); refresh() } catch (e: any) { toast('error', e.message) }
  }
  const restore = async (row: any) => { await api.post(`${def.endpoint}/${row.id}/restore`); toast('success', 'Restored'); refresh() }
  const showHistory = async (row: any) => setHistory(await api.get(`${def.endpoint}/${row.id}/history`))

  return (
    <div>
      <PageHeader title={def.title} subtitle={def.subtitle} actions={<>
        {def.headerActions?.(refresh)}
        <button className="btn-ghost" onClick={() => download(def.endpoint + '/export' + qs({ fmt: 'csv', q: debounced, ...filters }))}>CSV</button>
        <button className="btn-ghost" onClick={() => download(def.endpoint + '/export' + qs({ fmt: 'xlsx', q: debounced, ...filters }))}>Excel</button>
        <button className="btn-ghost" onClick={() => download(def.endpoint + '/export' + qs({ fmt: 'pdf', q: debounced, ...filters }))}>PDF</button>
        {writable && def.canCreate !== false && <button className="btn-primary" onClick={() => setEditing({})}>+ Add</button>}
      </>} />
      <div className="card">
        <div className="flex flex-wrap items-end gap-3 border-b border-slate-100 p-3">
          <input className="input max-w-xs" placeholder="Search…" value={q} onChange={e => setQ(e.target.value)} aria-label="Search" />
          {def.filters?.map(f0 => {
            // Section lists follow the academic year picked here; changing the year clears the section picked.
            const yv = yearFilter ? filters[yearFilter.name] : undefined
            const f = f0 !== yearFilter && f0.ref?.url.includes('academic_year_id=current') && yv
              ? { ...f0, ref: { ...f0.ref, url: f0.ref.url.replace('academic_year_id=current', `academic_year_id=${yv}`) } } : f0
            const dependents = f0 === yearFilter ? (def.filters || []).filter(x => x !== f0 && x.ref?.url.includes('academic_year_id=current')).map(x => x.name) : []
            return <div key={f.name} className="w-44"><FieldInput f={f} value={filters[f.name]} onChange={v => {
              setFilters(x => ({ ...x, [f.name]: v ?? undefined, ...Object.fromEntries(dependents.map(d => [d, undefined])) })); setPage(1)
            }} /></div>
          })}
          <label className="ml-auto flex items-center gap-2 text-sm text-slate-500">
            <input type="checkbox" checked={archived} onChange={e => setArchived(e.target.checked)} /> Show archived
          </label>
        </div>
        {list.isLoading ? <Spinner /> : list.error ? <ErrorBox error={list.error} retry={list.refetch} /> : !list.data?.items?.length ? (
          <Empty title={`No ${def.title.toLowerCase()} found`} hint={debounced ? 'Try a different search.' : writable ? 'Use “+ Add” to create the first record.' : undefined} />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-100">
                <thead className="bg-slate-50"><tr>{def.columns.map(c => <th key={c.key} className="th">{c.label}</th>)}<th className="th text-right">Actions</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {list.data.items.map((r: any) => (
                    <tr key={r.id} className={`hover:bg-slate-50 ${r.is_archived ? 'opacity-50' : ''}`}>
                      {def.columns.map(c => <td key={c.key} className="td">{cell(r, c)}</td>)}
                      <td className="td text-right">
                        <div className="flex justify-end gap-1">
                          {def.rowActions?.(r, refresh)}
                          {writable && def.canEdit !== false && !r.is_archived && <button className="btn-ghost btn-sm" onClick={() => setEditing(r)}>Edit</button>}
                          <button className="btn-ghost btn-sm" onClick={() => showHistory(r)} title="Change history">History</button>
                          {writable && def.canArchive !== false && (r.is_archived
                            ? <button className="btn-ghost btn-sm" onClick={() => restore(r)}>Restore</button>
                            : <button className="btn-ghost btn-sm text-red-600" onClick={() => archive(r)}>Archive</button>)}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={page} pageSize={pageSize} total={list.data.total} onPage={setPage} />
          </>
        )}
      </div>
      <Modal open={!!editing} wide title={editing?.id ? `Edit ${def.title.replace(/s$/, '')}` : `New ${def.title.replace(/s$/, '')}`} onClose={() => setEditing(null)}>
        {editing && <RecordForm fields={def.fields} isEdit={!!editing.id}
          initial={editing.id ? editing : Object.fromEntries(def.fields.filter(f => f.default !== undefined).map(f => [f.name, f.default]))} onSubmit={save} />}
      </Modal>
      <Modal open={!!history} wide title="Change history" onClose={() => setHistory(null)}>
        {history && (history.length ? (
          <ol className="space-y-3">
            {history.map(h => (
              <li key={h.id} className="rounded-lg border border-slate-200 p-3 text-sm">
                <div className="flex justify-between"><Badge value={h.action} /><span className="text-xs text-slate-500">{new Date(h.created_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} · user #{h.user_id ?? 'system'}</span></div>
                {h.reason && <div className="mt-1 text-slate-600">Reason: {h.reason}</div>}
                {h.before && h.after && (
                  <ul className="mt-2 text-xs">
                    {Object.keys(h.after).filter(k => JSON.stringify(h.before[k]) !== JSON.stringify(h.after[k]) && !['updated_at'].includes(k)).map(k => (
                      <li key={k}><b>{k}</b>: <span className="text-red-600 line-through">{JSON.stringify(h.before[k])}</span> → <span className="text-emerald-700">{JSON.stringify(h.after[k])}</span></li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ol>
        ) : <Empty title="No changes recorded" />)}
      </Modal>
    </div>
  )
}
