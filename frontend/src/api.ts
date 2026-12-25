// API client: bearer auth with automatic refresh-token rotation, JSON + multipart + file downloads.
export type Tokens = { access_token: string; refresh_token: string }

// Each browser tab keeps its own sign-in (sessionStorage), so an admin tab and a parent tab can be open side by side,
// and a new tab asks for the login. "Keep me signed in on this device" also keeps it in localStorage, so a phone stays
// signed in after the app is closed.
const KEY = 'mo.tokens'
const read = (s: () => Storage): Tokens | null => { try { return JSON.parse(s().getItem(KEY) || 'null') } catch { return null } }
const tabTokens = read(() => sessionStorage)
let remember = !tabTokens && !!read(() => localStorage)
let tokens: Tokens | null = tabTokens || (remember ? read(() => localStorage) : null)
let onLogout: () => void = () => {}

export function setTokens(t: Tokens | null, keep?: boolean) {
  if (keep !== undefined) remember = keep
  tokens = t
  try { t ? sessionStorage.setItem(KEY, JSON.stringify(t)) : sessionStorage.removeItem(KEY) } catch { /* private mode */ }
  try {
    if (t && remember) localStorage.setItem(KEY, JSON.stringify(t))
    else if (!t || keep === false) localStorage.removeItem(KEY)
  } catch { /* private mode */ }
}
export const getRefresh = () => tokens?.refresh_token || ''
export const getAccess = () => tokens?.access_token || ''
export const hasSession = () => !!tokens
export function onSessionEnd(fn: () => void) { onLogout = fn }

export class ApiError extends Error {
  status: number
  data: any
  constructor(status: number, message: string, data?: any) { super(message); this.status = status; this.data = data }
}

function messageOf(data: any, status: number): string {
  const d = data?.detail
  if (typeof d === 'string') return d
  if (d?.message) return d.message
  if (Array.isArray(d)) return d.map((e: any) => {
    const name = String((e.loc || []).slice(1).join(' ') || 'A field').replace(/_id$/, '').replace(/_/g, ' ')
    const what = name.charAt(0).toUpperCase() + name.slice(1)
    return /field required|missing/i.test(e.msg || '') ? `${what} is missing. Please fill it in.` : `${what}: ${String(e.msg || '').replace(/^Value error, /, '')}`
  }).join(' ')
  return status === 0 ? 'Network error — is the server running?' : `Request failed (${status})`
}

let refreshing: Promise<boolean> | null = null
async function refresh(): Promise<boolean> {
  if (!tokens?.refresh_token) return false
  refreshing ??= fetch('/api/auth/refresh', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh_token: tokens.refresh_token }),
  }).then(async r => {
    if (!r.ok) return false
    const d = await r.json()
    setTokens({ access_token: d.access_token, refresh_token: d.refresh_token })
    return true
  }).catch(() => false).finally(() => { setTimeout(() => (refreshing = null), 0) })
  return refreshing
}

export async function request<T = any>(method: string, url: string, body?: any, opts: { raw?: boolean; retry?: boolean } = {}): Promise<T> {
  const headers: Record<string, string> = {}
  if (tokens) headers.Authorization = `Bearer ${tokens.access_token}`
  let payload: BodyInit | undefined
  if (body instanceof FormData) payload = body
  else if (body instanceof Blob) { headers['Content-Type'] = body.type || 'application/octet-stream'; payload = body }
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body) }
  let r: Response
  try { r = await fetch(url, { method, headers, body: payload }) } catch { throw new ApiError(0, messageOf(null, 0)) }
  if (r.status === 401 && tokens && opts.retry !== false && !url.startsWith('/api/auth/login')) {
    if (await refresh()) return request<T>(method, url, body, { ...opts, retry: false })
    setTokens(null)
    onLogout()
  }
  if (opts.raw) {
    if (!r.ok) throw new ApiError(r.status, messageOf(await r.json().catch(() => null), r.status))
    return r as any
  }
  const data = r.status === 204 ? null : await r.json().catch(() => null)
  if (!r.ok) throw new ApiError(r.status, messageOf(data, r.status), data)
  return data as T
}

export const api = {
  get: <T = any>(u: string) => request<T>('GET', u),
  post: <T = any>(u: string, b?: any) => request<T>('POST', u, b ?? {}),
  patch: <T = any>(u: string, b: any) => request<T>('PATCH', u, b),
  put: <T = any>(u: string, b: any) => request<T>('PUT', u, b),
  del: <T = any>(u: string) => request<T>('DELETE', u),
}

export function qs(params: Record<string, any>): string {
  const p = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') p.set(k, String(v)) })
  const s = p.toString()
  return s ? `?${s}` : ''
}

/** Download/open an authenticated file (PDF, CSV, XLSX). */
export async function download(url: string, filename?: string, open = false) {
  const r: Response = await request('GET', url, undefined, { raw: true })
  const blob = await r.blob()
  const href = URL.createObjectURL(blob)
  if (open && blob.type === 'application/pdf') {
    window.open(href, '_blank')
  } else {
    const cd = r.headers.get('content-disposition') || ''
    const a = document.createElement('a')
    a.href = href
    a.download = filename || /filename="([^"]+)"/.exec(cd)?.[1] || 'download'
    document.body.appendChild(a); a.click(); a.remove()
  }
  setTimeout(() => URL.revokeObjectURL(href), 60_000)
}

// ── formatting (Asia/Kolkata, DD-MM-YYYY, INR) ──
export function fmtDate(v?: string | null): string {
  if (!v) return '—'
  const d = v.length <= 10 ? new Date(v + 'T00:00:00') : new Date(v)
  if (isNaN(d.getTime())) return v
  return d.toLocaleDateString('en-GB', { timeZone: 'Asia/Kolkata', day: '2-digit', month: '2-digit', year: 'numeric' }).replace(/\//g, '-')
}
export function fmtDateTime(v?: string | null): string {
  if (!v) return '—'
  const d = new Date(v)
  return `${fmtDate(v)} ${d.toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit' })}`
}
export function inr(v?: number | string | null): string {
  const n = Number(v || 0)
  return '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
}
export const today = () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' })
export function ago(v?: string | null): string {
  if (!v) return 'never'
  const s = Math.round((Date.now() - new Date(v).getTime()) / 1000)
  if (s < 60) return `${s}s ago`
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  return `${Math.round(s / 3600)} h ago`
}
