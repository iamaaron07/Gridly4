import { useQuery, useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, tokenStore } from '@/api/client'
import type { Me, Membership } from '@/api/types'

interface Session {
  me: Me | null
  loading: boolean
  login: (token: string, me: Me) => void
  logout: () => void
  refresh: () => void
  community: Membership | null
  communityId: number | null
  setCommunityId: (id: number) => void
  canTrade: boolean
  isAdmin: boolean
}

const Ctx = createContext<Session | null>(null)
const COMMUNITY_KEY = 'gridly4.community'

export function SessionProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const [token, setToken] = useState(tokenStore.get())
  const meQ = useQuery({ queryKey: ['me', token], queryFn: () => api<Me>('/auth/me'), enabled: !!token, retry: false })
  const [communityId, setCid] = useState<number | null>(() => {
    try { return Number(localStorage.getItem(COMMUNITY_KEY)) || null } catch { return null }
  })

  const logout = useCallback(() => {
    if (tokenStore.get()) api('/auth/logout', { method: 'POST' }).catch(() => undefined)
    tokenStore.set(null)
    setToken(null)
    qc.clear()
  }, [qc])

  useEffect(() => {
    const h = () => { setToken(null); qc.clear() }
    window.addEventListener('gridly4:logout', h)
    return () => window.removeEventListener('gridly4:logout', h)
  }, [qc])

  const me = token ? meQ.data ?? null : null
  const memberships = me?.memberships ?? []
  const community = memberships.find((m) => m.community_id === communityId) ?? memberships[0] ?? null

  useEffect(() => {
    if (community && community.community_id !== communityId) setCid(community.community_id)
  }, [community, communityId])

  const value = useMemo<Session>(() => ({
    me,
    loading: !!token && meQ.isLoading,
    login: (t, m) => { tokenStore.set(t); qc.setQueryData(['me', t], m); setToken(t) },
    logout,
    refresh: () => meQ.refetch(),
    community,
    communityId: community?.community_id ?? null,
    setCommunityId: (id) => { setCid(id); try { localStorage.setItem(COMMUNITY_KEY, String(id)) } catch { /* ignore */ } },
    canTrade: !!community && ['community_admin', 'energy_manager'].includes(community.role) || !!me?.is_platform_admin,
    isAdmin: !!me?.is_platform_admin,
  }), [me, token, meQ, logout, community, qc])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useSession() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useSession must be used inside SessionProvider')
  return v
}
