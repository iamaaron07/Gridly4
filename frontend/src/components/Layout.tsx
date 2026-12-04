import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AnimatePresence, motion } from 'framer-motion'
import {
  BarChart3, BatteryCharging, Bell, Blocks, Bot, Building2, Gauge, Leaf, LogOut, Menu, Plug, Settings, Shield,
  Store, TrendingUp, X,
} from 'lucide-react'
import { Suspense, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api } from '@/api/client'
import { useSession } from '@/hooks/session'
import { cn, fmtDateTime, titleCase } from '@/lib/format'
import { Badge, LoadingBlock } from './ui/primitives'

export const NAV = [
  { to: '/', label: 'Overview', icon: Gauge, end: true },
  { to: '/communities', label: 'Communities', icon: Building2, prominent: true },
  { to: '/marketplace', label: 'Energy Marketplace', icon: Store, prominent: true },
  { to: '/forecasting', label: 'AI Forecasting', icon: TrendingUp },
  { to: '/finance', label: 'Financial Analytics', icon: BarChart3 },
  { to: '/battery', label: 'Battery Management', icon: BatteryCharging },
  { to: '/carbon', label: 'Carbon Intelligence', icon: Leaf },
  { to: '/blockchain', label: 'Blockchain Ledger', icon: Blocks },
  { to: '/assistant', label: 'AI Assistant', icon: Bot },
  { to: '/integrations', label: 'Integrations', icon: Plug },
  { to: '/settings', label: 'Settings', icon: Settings },
]

function Logo() {
  return (
    <Link to="/" className="flex items-center gap-2.5 px-2">
      <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden><rect width="32" height="32" rx="9" fill="#c2ea4f" /><path d="M9 21.5 15 9l2.6 6.4H23L16.6 23l-1.8-5.2z" fill="#0f2a1f" /></svg>
      <span className="font-display text-xl font-semibold tracking-tight text-white">Gridly<span className="text-lime-400">4</span></span>
    </Link>
  )
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { isAdmin } = useSession()
  const items = isAdmin ? [...NAV, { to: '/admin', label: 'Administration', icon: Shield }] : NAV
  return (
    <nav aria-label="Main" className="flex h-full flex-col gap-1 px-3 py-5">
      <Logo />
      <div className="mt-6 space-y-0.5">
        {items.map(({ to, label, icon: Icon, ...rest }) => (
          <NavLink key={to} to={to} end={'end' in rest} onClick={onNavigate}
            className={({ isActive }) => cn('group flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors',
              isActive ? 'bg-white/10 text-white' : 'text-emerald-100/70 hover:bg-white/5 hover:text-white')}>
            {({ isActive }) => (<>
              <Icon className={cn('h-[18px] w-[18px]', isActive ? 'text-lime-400' : 'text-emerald-300/60 group-hover:text-emerald-200')} />
              <span className="flex-1">{label}</span>
              {'prominent' in rest && <span className="h-1.5 w-1.5 rounded-full bg-lime-400" title="Core module" />}
            </>)}
          </NavLink>
        ))}
      </div>
      <div className="mt-auto rounded-xl border border-white/10 bg-white/5 p-3 text-[11px] leading-relaxed text-emerald-100/70">
        Gridly4 coordinates energy information, matching and transaction records. It does not physically deliver electricity or operate the grid.
      </div>
    </nav>
  )
}

function CommunitySwitcher() {
  const { me, community, setCommunityId } = useSession()
  const ms = me?.memberships ?? []
  if (!ms.length) return <Link to="/communities?create=1" className="text-sm font-medium text-emerald-700 hover:underline">Create your first community →</Link>
  return (
    <div className="flex items-center gap-2">
      <label htmlFor="community-switch" className="hidden text-xs text-charcoal-500 sm:block">Community</label>
      <select id="community-switch" className="input w-auto max-w-[10rem] py-1.5 font-medium sm:max-w-[16rem]" value={community?.community_id ?? ''}
        onChange={(e) => setCommunityId(Number(e.target.value))}>
        {ms.map((m) => <option key={m.community_id} value={m.community_id}>{m.community_name}</option>)}
      </select>
      {community && <Badge tone="neutral" className="hidden md:inline-flex">{titleCase(community.role)}</Badge>}
    </div>
  )
}

function Notifications() {
  const [open, setOpen] = useState(false)
  const qc = useQueryClient()
  const nav = useNavigate()
  const q = useQuery({ queryKey: ['notifications'], queryFn: () => api<{ unread: number; items: { id: number; title: string; body: string; link: string | null; read: boolean; created_at: string }[] }>('/notifications'), refetchInterval: 30000 })
  const readAll = useMutation({ mutationFn: () => api('/notifications/read-all', { method: 'POST' }), onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }) })
  const readOne = useMutation({ mutationFn: (id: number) => api(`/notifications/${id}/read`, { method: 'POST' }), onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }) })
  return (
    <div className="relative">
      <button aria-label={`Notifications (${q.data?.unread ?? 0} unread)`} onClick={() => setOpen(!open)} className="relative rounded-lg p-2 text-charcoal-500 hover:bg-paper-100">
        <Bell className="h-5 w-5" />
        {!!q.data?.unread && <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-lime-400 px-1 text-[10px] font-bold text-forest-950">{q.data.unread}</span>}
      </button>
      <AnimatePresence>
        {open && (
          <motion.div initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
            className="absolute right-0 z-40 mt-2 w-80 rounded-2xl border border-paper-200 bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-paper-100 px-4 py-3">
              <span className="text-sm font-semibold">Notifications</span>
              <button className="text-xs font-medium text-emerald-700 hover:underline disabled:opacity-40" disabled={!q.data?.unread} onClick={() => readAll.mutate()}>Mark all read</button>
            </div>
            <ul className="max-h-96 overflow-y-auto">
              {(q.data?.items ?? []).length === 0 && <li className="p-4 text-sm text-charcoal-500">No notifications yet.</li>}
              {q.data?.items.map((n) => (
                <li key={n.id}>
                  <button className={cn('block w-full px-4 py-3 text-left hover:bg-paper-50', !n.read && 'bg-emerald-50/40')}
                    onClick={() => { readOne.mutate(n.id); setOpen(false); if (n.link) nav(n.link) }}>
                    <div className="flex items-center gap-2 text-sm font-medium">{!n.read && <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />}{n.title}</div>
                    <div className="text-xs text-charcoal-500">{n.body}</div>
                    <div className="mt-0.5 text-[10px] text-charcoal-400">{fmtDateTime(n.created_at)}</div>
                  </button>
                </li>
              ))}
            </ul>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

export function Layout() {
  const { me, logout } = useSession()
  const [mobile, setMobile] = useState(false)
  const loc = useLocation()
  return (
    <div className="min-h-screen lg:pl-64">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 bg-forest-900 lg:block"><Sidebar /></aside>
      <AnimatePresence>
        {mobile && (
          <motion.div className="fixed inset-0 z-40 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <div className="absolute inset-0 bg-forest-950/50" onClick={() => setMobile(false)} />
            <motion.aside initial={{ x: -280 }} animate={{ x: 0 }} exit={{ x: -280 }} transition={{ type: 'tween', duration: 0.2 }}
              className="absolute inset-y-0 left-0 w-64 bg-forest-900">
              <button aria-label="Close menu" className="absolute right-3 top-5 text-white" onClick={() => setMobile(false)}><X className="h-5 w-5" /></button>
              <Sidebar onNavigate={() => setMobile(false)} />
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>
      <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-paper-200 bg-paper/85 px-4 py-3 backdrop-blur md:px-8">
        <button aria-label="Open menu" className="rounded-lg p-2 hover:bg-paper-100 lg:hidden" onClick={() => setMobile(true)}><Menu className="h-5 w-5" /></button>
        <CommunitySwitcher />
        <div className="ml-auto flex items-center gap-1">
          <Notifications />
          <div className="hidden text-right sm:block">
            <div className="text-sm font-medium leading-tight">{me?.full_name}</div>
            <div className="text-[11px] text-charcoal-400">{me?.is_platform_admin ? 'Platform administrator' : me?.email}</div>
          </div>
          <button aria-label="Log out" title="Log out" onClick={logout} className="ml-1 rounded-lg p-2 text-charcoal-500 hover:bg-paper-100"><LogOut className="h-5 w-5" /></button>
        </div>
      </header>
      <main className="px-4 py-6 md:px-8 md:py-8">
        <motion.div key={loc.pathname} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
          <Suspense fallback={<LoadingBlock rows={5} />}><Outlet /></Suspense>
        </motion.div>
      </main>
    </div>
  )
}
