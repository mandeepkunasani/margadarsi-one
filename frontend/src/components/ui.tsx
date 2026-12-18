import { createPortal } from 'react-dom'
import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from 'react'

// ── Toasts ──
type Toast = { id: number; kind: 'success' | 'error' | 'info'; text: string }
const ToastCtx = createContext<(kind: Toast['kind'], text: string) => void>(() => {})
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([])
  const push = useCallback((kind: Toast['kind'], text: string) => {
    const id = Date.now() + Math.random()
    setItems(x => [...x, { id, kind, text }])
    setTimeout(() => setItems(x => x.filter(t => t.id !== id)), 5000)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed bottom-4 right-4 z-[2000] flex w-80 flex-col gap-2" role="status" aria-live="polite">
        {items.map(t => (
          <div key={t.id} className={`rounded-lg px-4 py-3 text-sm shadow-lg ${t.kind === 'success' ? 'bg-emerald-600 text-white' : t.kind === 'error' ? 'bg-red-600 text-white' : 'bg-slate-800 text-white'}`}>
            {t.text}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}
export const useToast = () => useContext(ToastCtx)

// ── Basic building blocks ──
export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 p-6 text-sm text-slate-500" role="status">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand-600 border-t-transparent" />{label}
    </div>
  )
}
export function ErrorBox({ error, retry }: { error: any; retry?: () => void }) {
  return (
    <div className="m-2 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700" role="alert">
      {error?.message || String(error)} {retry && <button className="ml-2 underline" onClick={retry}>Try again</button>}
    </div>
  )
}
export function Empty({ title = 'Nothing here yet', hint, action }: { title?: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 p-10 text-center">
      <div className="text-3xl">📭</div>
      <div className="font-medium text-slate-700">{title}</div>
      {hint && <div className="max-w-md text-sm text-slate-500">{hint}</div>}
      {action}
    </div>
  )
}
export function Card({ title, actions, children, className = '' }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-700">{title}</h2>
          <div className="flex flex-wrap gap-2">{actions}</div>
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  )
}
export function Stat({ label, value, hint, tone = 'brand', icon }: { label: string; value: ReactNode; hint?: ReactNode; tone?: 'brand' | 'green' | 'red' | 'amber' | 'slate'; icon?: string }) {
  const tones = { brand: 'bg-brand-50 text-brand-700', green: 'bg-emerald-50 text-emerald-700', red: 'bg-red-50 text-red-700', amber: 'bg-amber-50 text-amber-700', slate: 'bg-slate-100 text-slate-700' }
  return (
    <div className="card flex items-start gap-3 p-4">
      {icon && <div className={`grid h-10 w-10 shrink-0 place-items-center rounded-lg text-lg ${tones[tone]}`}>{icon}</div>}
      <div className="min-w-0">
        <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
        <div className="mt-0.5 break-words text-xl font-semibold leading-tight text-slate-800 xl:text-2xl">{value ?? '—'}</div>
        {hint && <div className="mt-0.5 text-xs text-slate-500">{hint}</div>}
      </div>
    </div>
  )
}
const BADGE: Record<string, string> = {
  active: 'bg-emerald-100 text-emerald-700', paid: 'bg-emerald-100 text-emerald-700', success: 'bg-emerald-100 text-emerald-700', present: 'bg-emerald-100 text-emerald-700',
  approved: 'bg-emerald-100 text-emerald-700', published: 'bg-emerald-100 text-emerald-700', completed: 'bg-emerald-100 text-emerald-700', resolved: 'bg-emerald-100 text-emerald-700',
  admitted: 'bg-emerald-100 text-emerald-700', returned: 'bg-emerald-100 text-emerald-700', reviewed: 'bg-emerald-100 text-emerald-700', pass: 'bg-emerald-100 text-emerald-700',
  pending: 'bg-amber-100 text-amber-800', partial: 'bg-amber-100 text-amber-800', late: 'bg-amber-100 text-amber-800', half_day: 'bg-amber-100 text-amber-800',
  under_review: 'bg-amber-100 text-amber-800', marks_entry: 'bg-amber-100 text-amber-800', started: 'bg-sky-100 text-sky-800', submitted: 'bg-sky-100 text-sky-800',
  planned: 'bg-slate-100 text-slate-700', draft: 'bg-slate-100 text-slate-700', scheduled: 'bg-sky-100 text-sky-800', issued: 'bg-sky-100 text-sky-800',
  open: 'bg-red-100 text-red-700', critical: 'bg-red-100 text-red-700', high: 'bg-red-100 text-red-700', unpaid: 'bg-red-100 text-red-700', absent: 'bg-red-100 text-red-700',
  rejected: 'bg-red-100 text-red-700', failed: 'bg-red-100 text-red-700', fail: 'bg-red-100 text-red-700', deactivated: 'bg-slate-200 text-slate-600', cancelled: 'bg-slate-200 text-slate-600',
  leave: 'bg-violet-100 text-violet-700', maintenance: 'bg-amber-100 text-amber-800', waitlisted: 'bg-violet-100 text-violet-700', not_configured: 'bg-slate-200 text-slate-600',
}
export function Badge({ value }: { value?: string | null }) {
  if (!value) return <span className="text-slate-400">—</span>
  return <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${BADGE[value] || 'bg-slate-100 text-slate-700'}`}>{value.replace(/_/g, ' ')}</span>
}
export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold text-slate-800 md:text-2xl">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

// ── Modal & confirm ──
export function Modal({ open, title, onClose, children, wide }: { open: boolean; title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    if (open) window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [open, onClose])
  useEffect(() => { // keep the page behind still while a pop-up is open
    if (!open) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { document.body.style.overflow = prev }
  }, [open])
  if (!open) return null
  // Rendered straight into <body>, so an animated page can't trap the pop-up inside itself on iPhone.
  return createPortal(
    <div className="modal-backdrop fixed inset-0 z-[1500] flex items-end justify-center bg-slate-900/50 sm:items-start sm:p-4 sm:pt-10" onMouseDown={e => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label={title}
        className={`modal-panel flex w-full flex-col overflow-hidden rounded-t-2xl bg-white shadow-xl dark:bg-slate-800 sm:rounded-2xl ${wide ? 'sm:max-w-4xl' : 'sm:max-w-xl'}`}>
        <div className="flex shrink-0 items-center justify-between gap-3 border-b border-slate-100 px-4 py-3 dark:border-slate-700 sm:px-5">
          <h3 className="min-w-0 truncate font-semibold">{title}</h3>
          <button className="grid h-9 w-9 shrink-0 place-items-center rounded-full text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-700" onClick={onClose} aria-label="Close">✕</button>
        </div>
        <div className="modal-body min-h-0 flex-1 overflow-y-auto overscroll-contain p-4 sm:p-5">{children}</div>
      </div>
    </div>, document.body)
}
type ConfirmOpts = { title: string; message: string; confirmText?: string; danger?: boolean; reason?: boolean }
const ConfirmCtx = createContext<(o: ConfirmOpts) => Promise<string | false>>(async () => false)
export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<(ConfirmOpts & { resolve: (v: string | false) => void }) | null>(null)
  const [reason, setReason] = useState('')
  const ask = useCallback((o: ConfirmOpts) => new Promise<string | false>(resolve => { setReason(''); setState({ ...o, resolve }) }), [])
  const close = (v: string | false) => { state?.resolve(v); setState(null) }
  return (
    <ConfirmCtx.Provider value={ask}>
      {children}
      <Modal open={!!state} title={state?.title || ''} onClose={() => close(false)}>
        <p className="text-sm text-slate-600">{state?.message}</p>
        {state?.reason && <textarea className="input mt-3" rows={2} placeholder="Reason (recorded in the audit log)" value={reason} onChange={e => setReason(e.target.value)} />}
        <div className="mt-5 flex justify-end gap-2">
          <button className="btn-ghost" onClick={() => close(false)}>Cancel</button>
          <button className={state?.danger ? 'btn-danger' : 'btn-primary'} disabled={!!state?.reason && !reason.trim()} onClick={() => close(reason || 'ok')}>
            {state?.confirmText || 'Confirm'}
          </button>
        </div>
      </Modal>
    </ConfirmCtx.Provider>
  )
}
export const useConfirm = () => useContext(ConfirmCtx)

// ── Form field ──
export function Field({ label, error, children, hint, required }: { label: string; error?: string; hint?: string; children: ReactNode; required?: boolean }) {
  return (
    <label className="block">
      <span className="label">{label}{required && <span className="text-red-500"> *</span>}</span>
      {children}
      {hint && !error && <span className="mt-1 block text-xs text-slate-400">{hint}</span>}
      {error && <span className="mt-1 block text-xs text-red-600">{error}</span>}
    </label>
  )
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  return (
    <div className="flex items-center justify-between gap-2 border-t border-slate-100 px-3 py-2 text-sm text-slate-500">
      <span>{total} record{total === 1 ? '' : 's'}</span>
      <div className="flex items-center gap-2">
        <button className="btn-ghost btn-sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>‹ Prev</button>
        <span>Page {page} / {pages}</span>
        <button className="btn-ghost btn-sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next ›</button>
      </div>
    </div>
  )
}

export function Tabs({ tabs, value, onChange }: { tabs: { key: string; label: string }[]; value: string; onChange: (k: string) => void }) {
  return (
    <div className="mb-4 flex gap-1 overflow-x-auto border-b border-slate-200" role="tablist">
      {tabs.map(t => (
        <button key={t.key} role="tab" aria-selected={value === t.key} onClick={() => onChange(t.key)}
          className={`whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium ${value === t.key ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-500 hover:text-slate-700'}`}>
          {t.label}
        </button>
      ))}
    </div>
  )
}

export function SimpleTable({ columns, rows, empty = 'No records' }: { columns: { key: string; label: string; render?: (r: any) => ReactNode; className?: string }[]; rows: any[]; empty?: string }) {
  if (!rows?.length) return <Empty title={empty} />
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full divide-y divide-slate-100">
        <thead className="bg-slate-50"><tr>{columns.map(c => <th key={c.key} className="th">{c.label}</th>)}</tr></thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r, i) => (
            <tr key={r.id ?? i} className="hover:bg-slate-50">
              {columns.map(c => <td key={c.key} className={`td ${c.className || ''}`}>{c.render ? c.render(r) : (r[c.key] ?? '—')}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// ── Error boundary: one failing page never blanks the whole app ──
import { Component } from 'react'
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: any }> {
  state = { error: null as any }
  static getDerivedStateFromError(error: any) { return { error } }
  componentDidCatch(error: any) { console.error('Page error:', error) }
  render() {
    if (this.state.error) return (
      <div className="card p-6" role="alert"><div className="font-semibold text-red-700">This page hit a problem.</div>
        <p className="mt-1 text-sm text-slate-600">{String(this.state.error?.message || this.state.error)}</p>
        <button className="btn-ghost mt-3" onClick={() => this.setState({ error: null })}>Try again</button></div>)
    return this.props.children
  }
}
