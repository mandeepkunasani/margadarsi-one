import { useQueryClient } from '@tanstack/react-query'
import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from 'react'
import { api, hasSession, onSessionEnd, request, setTokens } from './api'

export type User = {
  id: number; username: string; full_name: string; email?: string; phone?: string
  roles: string[]; permissions: string[]; home: string; mfa_enabled: boolean; status: string; preferred_language: string
}

type Ctx = {
  user: User | null; loading: boolean
  login: (username: string, password: string, mfa_code?: string) => Promise<User>
  logout: () => Promise<void>; reload: () => Promise<void>
  can: (perm: string) => boolean; hasRole: (...r: string[]) => boolean
}
const AuthCtx = createContext<Ctx>(null as any)

export function canDo(perms: string[], needed: string): boolean {
  if (perms.includes('*') || perms.includes(needed)) return true
  const [mod, action] = needed.split(':')
  return perms.includes(`${mod}:*`) || perms.includes(`*:${action}`)
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(hasSession())
  const qc = useQueryClient()
  // a new login must never see the last login's cached pages or saved child choice
  const fresh = () => { qc.clear(); try { localStorage.removeItem('mo.child') } catch { /* */ } }

  const reload = useCallback(async () => {
    if (!hasSession()) { setUser(null); setLoading(false); return }
    try { setUser(await api.get<User>('/api/auth/me')) } catch { setUser(null) } finally { setLoading(false) }
  }, [])

  useEffect(() => { onSessionEnd(() => setUser(null)); reload() }, [reload])

  const login = async (username: string, password: string, mfa_code?: string) => {
    const d = await request<any>('POST', '/api/auth/login', { username, password, mfa_code })
    fresh()
    setTokens({ access_token: d.access_token, refresh_token: d.refresh_token })
    setUser(d.user)
    return d.user as User
  }
  const logout = async () => {
    try {
      const raw = JSON.parse(localStorage.getItem('mo.tokens') || 'null')
      if (raw?.refresh_token) await request('POST', '/api/auth/logout', { refresh_token: raw.refresh_token }, { retry: false })
    } catch { /* ignore */ }
    setTokens(null)
    fresh()
    setUser(null)
  }
  const can = (perm: string) => !!user && canDo(user.permissions, perm)
  const hasRole = (...r: string[]) => !!user && r.some(x => user.roles.includes(x))
  return <AuthCtx.Provider value={{ user, loading, login, logout, reload, can, hasRole }}>{children}</AuthCtx.Provider>
}

export const useAuth = () => useContext(AuthCtx)
