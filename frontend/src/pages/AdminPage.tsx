import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { toast } from 'sonner'
import { api } from '@/api/client'
import { axisProps, gridProps, tooltipStyle } from '@/components/charts/theme'
import { Stat, StatusBadge } from '@/components/ui/domain'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader, Tabs } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { axisLabel, fmtDateTime, fmtNum } from '@/lib/format'

type Tab = 'overview' | 'users' | 'audit' | 'models' | 'errors'

function Overview() {
  const q = useQuery({ queryKey: ['admin-stats'], queryFn: () => api<Record<string, unknown> & { actions_by_day: { day: string; count: number }[]; chain_by_status: Record<string, number> }>('/admin/stats') })
  if (q.isLoading) return <LoadingBlock />
  if (q.error) return <ErrorState error={q.error} />
  const s = q.data!
  const n = (k: string) => fmtNum(s[k] as number)
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Users" value={n('users')} sub={`${n('active_users')} active`} /><Stat label="Communities" value={n('communities')} sub={`${n('demo_communities')} demo`} />
        <Stat label="Open listings" value={`${n('open_offers')} / ${n('open_requirements')}`} sub="offers / requirements" /><Stat accent label="Trades" value={n('trades')} sub={`${n('settled_trades')} settled · ${n('simulated_trades')} simulated`} />
        <Stat label="Logins (7d)" value={n('logins_7d')} sub={`${n('failed_logins_7d')} failed`} /><Stat label="Chain failures" value={n('chain_failed')} sub={Object.entries(s.chain_by_status).map(([k, v]) => `${k} ${v}`).join(' · ')} />
      </div>
      <Card><CardHeader title="Platform activity (audited actions per day)" />
        <div className="h-60 p-4"><ResponsiveContainer><BarChart data={s.actions_by_day}><CartesianGrid {...gridProps} /><XAxis dataKey="day" {...axisProps} tickFormatter={(v) => axisLabel(v, 'daily')} /><YAxis {...axisProps} width={36} /><Tooltip {...tooltipStyle} labelFormatter={(v) => axisLabel(String(v), 'daily')} /><Bar dataKey="count" fill="#047857" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div>
      </Card>
    </div>
  )
}

function Users() {
  const qc = useQueryClient()
  const { me } = useSession()
  const q = useQuery({ queryKey: ['admin-users'], queryFn: () => api<{ id: number; email: string; full_name: string; is_active: boolean; is_platform_admin: boolean; is_demo: boolean; created_at: string; memberships: { community: string; role: string }[] }[]>('/admin/users') })
  const m = useMutation({ mutationFn: (v: { id: number; body: Record<string, boolean> }) => api(`/admin/users/${v.id}`, { method: 'PATCH', body: v.body }), onSuccess: () => { toast.success('User updated'); qc.invalidateQueries({ queryKey: ['admin-users'] }) }, onError: (e: Error) => toast.error(e.message) })
  if (q.isLoading) return <LoadingBlock />
  return (
    <Card className="overflow-x-auto"><table className="w-full min-w-[800px] text-sm">
      <thead><tr className="border-b border-paper-100 text-left text-xs text-charcoal-500"><th className="px-4 py-2">User</th><th className="px-4 py-2">Memberships</th><th className="px-4 py-2">Status</th><th className="px-4 py-2 text-right">Actions</th></tr></thead>
      <tbody>{q.data?.map((u) => (
        <tr key={u.id} className="border-b border-paper-100 last:border-0">
          <td className="px-4 py-2.5"><div className="font-medium">{u.full_name}</div><div className="text-xs text-charcoal-500">{u.email}</div></td>
          <td className="px-4 py-2.5 text-xs">{u.memberships.map((x) => `${x.community.replace(' (Demo)', '')} (${x.role})`).join(', ') || '—'}</td>
          <td className="px-4 py-2.5"><div className="flex flex-wrap gap-1">{u.is_active ? <Badge tone="green">Active</Badge> : <Badge tone="red">Deactivated</Badge>}{u.is_platform_admin && <Badge tone="dark">Admin</Badge>}{u.is_demo && <Badge tone="amber">Demo</Badge>}</div></td>
          <td className="px-4 py-2.5 text-right"><div className="flex justify-end gap-1">
            <Button size="sm" variant="secondary" disabled={u.id === me?.id} onClick={() => m.mutate({ id: u.id, body: { is_active: !u.is_active } })}>{u.is_active ? 'Deactivate' : 'Activate'}</Button>
            <Button size="sm" variant="ghost" disabled={u.id === me?.id} onClick={() => m.mutate({ id: u.id, body: { is_platform_admin: !u.is_platform_admin } })}>{u.is_platform_admin ? 'Revoke admin' : 'Make admin'}</Button>
          </div></td>
        </tr>
      ))}</tbody>
    </table></Card>
  )
}

function Audit() {
  const [action, setAction] = useState('')
  const [page, setPage] = useState(0)
  const q = useQuery({ queryKey: ['audit', action, page], queryFn: () => api<{ total: number; items: { id: number; user_id: number | null; community_id: number | null; action: string; entity_type: string; entity_id: string | null; details: Record<string, unknown>; ip: string | null; at: string }[] }>('/admin/audit-logs', { query: { action, limit: 50, offset: page * 50 } }) })
  return (
    <Card>
      <div className="flex items-center gap-2 border-b border-paper-100 p-3"><input aria-label="Filter actions" className="input w-64" placeholder="Filter action (e.g. trade, login)…" value={action} onChange={(e) => { setAction(e.target.value); setPage(0) }} />
        <span className="ml-auto text-xs text-charcoal-500">{q.data?.total ?? 0} entries</span>
        <Button size="sm" variant="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Prev</Button><Button size="sm" variant="secondary" disabled={(page + 1) * 50 >= (q.data?.total ?? 0)} onClick={() => setPage(page + 1)}>Next</Button></div>
      {q.isLoading ? <LoadingBlock /> : (
        <div className="overflow-x-auto"><table className="w-full min-w-[800px] text-xs">
          <thead><tr className="border-b border-paper-100 text-left text-charcoal-500"><th className="px-4 py-2">Time</th><th className="px-4 py-2">Action</th><th className="px-4 py-2">Entity</th><th className="px-4 py-2">User / community</th><th className="px-4 py-2">Details</th></tr></thead>
          <tbody>{q.data?.items.map((a) => (
            <tr key={a.id} className="border-b border-paper-100 last:border-0 align-top"><td className="whitespace-nowrap px-4 py-2">{fmtDateTime(a.at)}</td><td className="px-4 py-2 font-medium">{a.action}</td><td className="px-4 py-2">{a.entity_type} {a.entity_id}</td><td className="px-4 py-2">{a.user_id ?? '—'} / {a.community_id ?? '—'}</td><td className="max-w-md truncate px-4 py-2 font-mono" title={JSON.stringify(a.details)}>{JSON.stringify(a.details)}</td></tr>
          ))}</tbody>
        </table></div>
      )}
    </Card>
  )
}

function Models() {
  const q = useQuery({ queryKey: ['model-perf'], queryFn: () => api<{ id: number; community: string; target: string; model_name: string; mae: number; rmse: number; mape: number | null; n_test: number; created_at: string }[]>('/admin/model-performance') })
  if (q.isLoading) return <LoadingBlock />
  if (!q.data?.length) return <Card><EmptyState title="No forecast evaluations yet" /></Card>
  return (
    <Card className="overflow-x-auto"><table className="w-full min-w-[700px] text-sm">
      <thead><tr className="border-b border-paper-100 text-left text-xs text-charcoal-500"><th className="px-4 py-2">When</th><th className="px-4 py-2">Community</th><th className="px-4 py-2">Target</th><th className="px-4 py-2">Selected model</th><th className="px-4 py-2 text-right">MAE</th><th className="px-4 py-2 text-right">RMSE</th><th className="px-4 py-2 text-right">MAPE</th></tr></thead>
      <tbody>{q.data.map((e) => (
        <tr key={e.id} className="border-b border-paper-100 last:border-0"><td className="px-4 py-2 text-xs">{fmtDateTime(e.created_at)}</td><td className="px-4 py-2">{e.community}</td><td className="px-4 py-2 capitalize">{e.target}</td><td className="px-4 py-2 font-mono text-xs">{e.model_name}</td>
          <td className="num px-4 py-2 text-right">{fmtNum(e.mae, 2)}</td><td className="num px-4 py-2 text-right">{fmtNum(e.rmse, 2)}</td><td className="num px-4 py-2 text-right">{e.mape === null ? '—' : `${fmtNum(e.mape, 1)}%`}</td></tr>
      ))}</tbody>
    </table></Card>
  )
}

function Errors() {
  const q = useQuery({ queryKey: ['admin-errors'], queryFn: () => api<{ system: { at: string; details: Record<string, string> }[]; blockchain: { id: number; trade_id: number; event_type: string; error: string; at: string }[]; integrations: { key: string; name: string; error: string; at: string | null }[] }>('/admin/errors') })
  if (q.isLoading) return <LoadingBlock />
  const d = q.data!
  return (
    <div className="grid gap-5 lg:grid-cols-3">
      <Card><CardHeader title="Server errors" subtitle="Unhandled exceptions (reference IDs)" />{d.system.length === 0 ? <EmptyState title="No server errors recorded" /> : <ul className="divide-y divide-paper-100 text-xs">{d.system.map((e, i) => <li key={i} className="px-4 py-2"><b>{e.details.error}</b> {e.details.method} {e.details.path}<div className="text-charcoal-500">{e.details.message}</div><div className="text-charcoal-400">{fmtDateTime(e.at)}</div></li>)}</ul>}</Card>
      <Card><CardHeader title="Failed chain transactions" />{d.blockchain.length === 0 ? <EmptyState title="None" /> : <ul className="divide-y divide-paper-100 text-xs">{d.blockchain.map((e) => <li key={e.id} className="px-4 py-2"><Link to={`/marketplace/trades/${e.trade_id}`} className="font-medium text-emerald-700">trade #{e.trade_id}</Link> · {e.event_type}<div className="break-words text-red-700">{e.error}</div></li>)}</ul>}</Card>
      <Card><CardHeader title="Integration errors" />{d.integrations.length === 0 ? <EmptyState title="None" /> : <ul className="divide-y divide-paper-100 text-xs">{d.integrations.map((e) => <li key={e.key} className="px-4 py-2"><b>{e.name}</b> <StatusBadge status="error" /><div className="text-red-700">{e.error}</div></li>)}</ul>}</Card>
    </div>
  )
}

export function AdminPage() {
  const { isAdmin } = useSession()
  const [tab, setTab] = useState<Tab>('overview')
  if (!isAdmin) return <Card><EmptyState title="Administrators only" body="This area requires the platform administrator role." /></Card>
  return (
    <div className="space-y-5">
      <PageHeader title="Administration" subtitle="Users, marketplace oversight, audit logs, model performance and error monitoring." actions={<Link to="/integrations"><Button variant="secondary">Integration health</Button></Link>} />
      <Tabs value={tab} onChange={setTab} items={[{ value: 'overview', label: 'System analytics' }, { value: 'users', label: 'Users' }, { value: 'audit', label: 'Audit log' }, { value: 'models', label: 'Model performance' }, { value: 'errors', label: 'Errors' }]} />
      {tab === 'overview' && <Overview />}{tab === 'users' && <Users />}{tab === 'audit' && <Audit />}{tab === 'models' && <Models />}{tab === 'errors' && <Errors />}
    </div>
  )
}
