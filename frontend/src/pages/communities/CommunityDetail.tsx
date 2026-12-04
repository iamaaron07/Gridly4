import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Database, FileUp, RefreshCw, Trash2, UserPlus } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Area, Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { toast } from 'sonner'
import { api } from '@/api/client'
import type { Community } from '@/api/types'
import { C, axisProps, gridProps, tooltipStyle } from '@/components/charts/theme'
import { GranularityPicker, RangePicker, rangeQuery, useRange, type Granularity } from '@/components/Filters'
import { DataSourceBadge, InfoNote } from '@/components/ui/domain'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, LoadingBlock, PageHeader, Tabs } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { axisLabel, fmtDateTime, fmtKwh, fmtNum, titleCase } from '@/lib/format'
import { SettingsForm } from './SettingsForm'

type Tab = 'energy' | 'members' | 'data' | 'settings'
const ROLES = ['community_admin', 'energy_manager', 'member', 'viewer']

export function useEnergy(communityId: number | null, range: ReturnType<typeof useRange>['range'], granularity: Granularity) {
  const anchor = useQuery({ queryKey: ['energy-anchor', communityId], enabled: !!communityId,
    queryFn: () => api<{ end: string }>(`/communities/${communityId}/energy`, { query: { granularity: 'monthly' } }) })
  const rq = rangeQuery(range, anchor.data?.end)
  return useQuery({
    queryKey: ['energy', communityId, rq, granularity], enabled: !!communityId && (range.preset === 'custom' ? !!(rq.start && rq.end) : !!anchor.data),
    queryFn: () => api<{ rows: { period: string; consumption_kwh: number; generation_kwh: number; surplus_kwh: number; deficit_kwh: number }[]; totals: Record<string, number>; data_sources: string[]; start: string; end: string }>(
      `/communities/${communityId}/energy`, { query: { ...rq, granularity } }),
  })
}

function EnergyTab({ id }: { id: number }) {
  const { range, setRange } = useRange('30')
  const [g, setG] = useState<Granularity>('daily')
  const q = useEnergy(id, range, g)
  return (
    <Card>
      <CardHeader title="Consumption, generation, surplus & deficit" subtitle={q.data ? `${fmtDateTime(q.data.start)} – ${fmtDateTime(q.data.end)}` : undefined}
        action={<div className="flex flex-wrap items-center gap-2"><RangePicker value={range} onChange={setRange} /><GranularityPicker value={g} onChange={setG} options={['hourly', 'daily', 'weekly', 'monthly']} /></div>} />
      {q.isLoading ? <LoadingBlock /> : q.error ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : !q.data?.rows.length ? <EmptyState title="No energy data in this range" body="Import a CSV or generate simulated data in the Data tab." /> : (
        <>
          <div className="flex flex-wrap gap-6 px-5 pt-4 text-sm">
            <div><span className="label">Consumption</span><div className="num font-semibold">{fmtKwh(q.data.totals.consumption_kwh)}</div></div>
            <div><span className="label">Generation</span><div className="num font-semibold">{fmtKwh(q.data.totals.generation_kwh)}</div></div>
            <div><span className="label">Net</span><div className="num font-semibold">{fmtKwh(q.data.totals.net_kwh)}</div></div>
            <div className="ml-auto self-center"><DataSourceBadge sources={q.data.data_sources} /></div>
          </div>
          <div className="h-80 p-4"><ResponsiveContainer>
            <ComposedChart data={q.data.rows}>
              <CartesianGrid {...gridProps} /><XAxis dataKey="period" {...axisProps} tickFormatter={(v) => axisLabel(v, g)} minTickGap={20} /><YAxis {...axisProps} width={60} />
              <Tooltip {...tooltipStyle} labelFormatter={(v) => axisLabel(String(v), g)} formatter={(v: number) => fmtKwh(v, 1)} /><Legend />
              <Bar dataKey="surplus_kwh" name="Surplus" fill={C.surplus} radius={[3, 3, 0, 0]} />
              <Bar dataKey="deficit_kwh" name="Deficit" fill={C.deficit} radius={[3, 3, 0, 0]} />
              <Area dataKey="generation_kwh" name="Generation" stroke={C.generation} fill={C.generation} fillOpacity={0.12} strokeWidth={2} />
              <Line dataKey="consumption_kwh" name="Consumption" stroke={C.consumption} dot={false} strokeWidth={2} />
            </ComposedChart>
          </ResponsiveContainer></div>
        </>
      )}
    </Card>
  )
}

function MembersTab({ id, isAdmin }: { id: number; isAdmin: boolean }) {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['members', id], queryFn: () => api<{ user_id: number; full_name: string; email: string; role: string; joined_at: string }[]>(`/communities/${id}/members`) })
  const [email, setEmail] = useState('')
  const [role, setRole] = useState('member')
  const inv = () => qc.invalidateQueries({ queryKey: ['members', id] })
  const add = useMutation({ mutationFn: () => api(`/communities/${id}/members`, { body: { email, role } }), onSuccess: () => { toast.success('Member added'); setEmail(''); inv() }, onError: (e: Error) => toast.error(e.message) })
  const change = useMutation({ mutationFn: (v: { uid: number; role: string }) => api(`/communities/${id}/members/${v.uid}`, { method: 'PATCH', body: { role: v.role } }), onSuccess: () => { toast.success('Role updated'); inv() }, onError: (e: Error) => toast.error(e.message) })
  const remove = useMutation({ mutationFn: (uid: number) => api(`/communities/${id}/members/${uid}`, { method: 'DELETE' }), onSuccess: () => { toast.success('Member removed'); inv() }, onError: (e: Error) => toast.error(e.message) })
  const submit = (e: FormEvent) => { e.preventDefault(); if (!/^\S+@\S+\.\S+$/.test(email)) return toast.error('Enter a valid email'); add.mutate() }
  return (
    <Card>
      <CardHeader title="Members & roles" subtitle="Admins manage settings and members; energy managers trade; members view and forecast; viewers are read-only." />
      {isAdmin && (
        <form onSubmit={submit} className="flex flex-wrap items-end gap-2 border-b border-paper-100 p-4">
          <div className="min-w-[220px] flex-1"><Field label="Add registered user by email" htmlFor="m-email"><input id="m-email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@example.com" /></Field></div>
          <select aria-label="Role" className="input w-44" value={role} onChange={(e) => setRole(e.target.value)}>{ROLES.map((r) => <option key={r} value={r}>{titleCase(r)}</option>)}</select>
          <Button type="submit" loading={add.isPending}><UserPlus className="h-4 w-4" />Add</Button>
        </form>
      )}
      {q.isLoading ? <LoadingBlock /> : (
        <table className="w-full text-sm">
          <thead><tr className="border-b border-paper-100 text-left text-xs text-charcoal-500"><th className="px-5 py-2">Name</th><th className="px-5 py-2">Email</th><th className="px-5 py-2">Role</th><th className="px-5 py-2" /></tr></thead>
          <tbody>{q.data?.map((m) => (
            <tr key={m.user_id} className="border-b border-paper-100 last:border-0">
              <td className="px-5 py-2.5 font-medium">{m.full_name}</td><td className="px-5 py-2.5 text-charcoal-500">{m.email}</td>
              <td className="px-5 py-2.5">{isAdmin ? (
                <select aria-label={`Role for ${m.full_name}`} className="input w-44 py-1" value={m.role} onChange={(e) => change.mutate({ uid: m.user_id, role: e.target.value })}>{ROLES.map((r) => <option key={r} value={r}>{titleCase(r)}</option>)}</select>
              ) : <Badge>{titleCase(m.role)}</Badge>}</td>
              <td className="px-5 py-2.5 text-right">{isAdmin && <Button size="sm" variant="ghost" aria-label={`Remove ${m.full_name}`} onClick={() => remove.mutate(m.user_id)}><Trash2 className="h-4 w-4" /></Button>}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </Card>
  )
}

interface Assets {
  buildings: { id: number; name: string; building_type: string; units: number }[]
  solar_systems: { id: number; name: string; capacity_kw: number; data_source: string }[]
  batteries: { id: number; name: string; capacity_kwh: number; data_source: string; hardware_control_enabled: boolean }[]
  meters: { id: number; serial: string; meter_type: string; data_source: string }[]
  data_coverage: { first: string | null; last: string | null; hours: number; by_source: Record<string, number> }
}

function DataTab({ id, canManage, isAdmin }: { id: number; canManage: boolean; isAdmin: boolean }) {
  const qc = useQueryClient()
  const fileRef = useRef<HTMLInputElement>(null)
  const q = useQuery({ queryKey: ['assets', id], queryFn: () => api<Assets>(`/communities/${id}/assets`) })
  const refreshAll = () => { qc.invalidateQueries() }
  const upload = useMutation({
    mutationFn: (f: File) => { const fd = new FormData(); fd.append('file', f); return api<{ hours_imported: number; warnings: string[]; first: string; last: string }>(`/communities/${id}/import-csv`, { form: fd, method: 'POST' }) },
    onSuccess: (r) => { toast.success(`Imported ${r.hours_imported} hours (${fmtDateTime(r.first)} – ${fmtDateTime(r.last)})`); r.warnings.forEach((w) => toast.warning(w)); refreshAll() },
    onError: (e: Error) => toast.error(e.message),
  })
  const sim = useMutation({ mutationFn: () => api<{ hours_generated: number }>(`/communities/${id}/simulate?days=120`, { method: 'POST' }), onSuccess: (r) => { toast.success(`Generated ${r.hours_generated} simulated hours`); refreshAll() }, onError: (e: Error) => toast.error(e.message) })
  const [bat, setBat] = useState({ name: 'Community battery', capacity_kwh: '200' })
  const addBat = useMutation({ mutationFn: () => api(`/communities/${id}/batteries`, { body: { name: bat.name, capacity_kwh: Number(bat.capacity_kwh), max_charge_kw: Number(bat.capacity_kwh) / 2, max_discharge_kw: Number(bat.capacity_kwh) / 2 } }), onSuccess: () => { toast.success('Battery added (simulated model). Re-generate simulated data to create its history.'); refreshAll() }, onError: (e: Error) => toast.error(e.message) })
  if (q.isLoading) return <LoadingBlock />
  if (q.error) return <ErrorState error={q.error} />
  const a = q.data!
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Card>
        <CardHeader title="Energy data" icon={<Database className="h-4 w-4" />} subtitle={a.data_coverage.first ? `${fmtDateTime(a.data_coverage.first)} – ${fmtDateTime(a.data_coverage.last)} · ${fmtNum(a.data_coverage.hours)} hours` : 'No data yet'} />
        <div className="space-y-4 p-5">
          <div className="flex flex-wrap gap-2">{Object.entries(a.data_coverage.by_source).map(([k, v]) => <Badge key={k} tone={k === 'simulated' ? 'amber' : 'blue'}>{titleCase(k)}: {fmtNum(v)} h</Badge>)}</div>
          <InfoNote>CSV columns: <code>timestamp, consumption_kwh, generation_kwh</code>. Timestamps without an offset are read as IST. Sub-hourly data is summed per local hour. Imported hours replace simulated ones.</InfoNote>
          <div className="flex flex-wrap gap-2">
            <input ref={fileRef} type="file" accept=".csv,text/csv" className="hidden" aria-label="CSV file" onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = '' }} />
            <Button disabled={!canManage} loading={upload.isPending} onClick={() => fileRef.current?.click()}><FileUp className="h-4 w-4" />Import CSV</Button>
            <a className="inline-flex items-center rounded-lg px-3 py-2 text-sm font-medium text-emerald-700 hover:bg-paper-100" href={`data:text/csv;charset=utf-8,${encodeURIComponent('timestamp,consumption_kwh,generation_kwh\n2026-12-01T00:00:00+05:30,42.5,0\n2026-12-01T01:00:00+05:30,40.1,0\n')}`} download="gridly4-template.csv">Download template</a>
            <Button variant="secondary" disabled={!isAdmin} loading={sim.isPending} onClick={() => sim.mutate()}><RefreshCw className="h-4 w-4" />Generate simulated data</Button>
          </div>
          {!canManage && <p className="text-xs text-charcoal-400">Importing requires the energy manager or admin role.</p>}
        </div>
      </Card>
      <Card>
        <CardHeader title="Assets" />
        <div className="space-y-4 p-5 text-sm">
          <div><div className="label mb-1">Solar systems</div>{a.solar_systems.length ? a.solar_systems.map((s) => <div key={s.id} className="flex justify-between"><span>{s.name}</span><span className="num">{fmtNum(s.capacity_kw)} kW <Badge tone={s.data_source === 'simulated' ? 'amber' : 'neutral'}>{s.data_source}</Badge></span></div>) : <span className="text-charcoal-400">None</span>}</div>
          <div><div className="label mb-1">Batteries</div>{a.batteries.length ? a.batteries.map((b) => <div key={b.id} className="flex justify-between"><span>{b.name}</span><span className="num">{fmtNum(b.capacity_kwh)} kWh <Badge tone="amber">simulated · no hardware control</Badge></span></div>) : <span className="text-charcoal-400">None</span>}</div>
          <div><div className="label mb-1">Meters</div>{a.meters.length ? a.meters.map((m) => <div key={m.id} className="flex justify-between"><span className="font-mono text-xs">{m.serial}</span><span>{m.meter_type} <Badge tone={m.data_source === 'simulated' ? 'amber' : 'blue'}>{m.data_source}</Badge></span></div>) : <span className="text-charcoal-400">None</span>}</div>
          <div><div className="label mb-1">Buildings</div>{a.buildings.length ? a.buildings.map((b) => <div key={b.id} className="flex justify-between"><span>{b.name}</span><span>{b.units} units</span></div>) : <span className="text-charcoal-400">None</span>}</div>
          {isAdmin && (
            <form className="flex flex-wrap items-end gap-2 border-t border-paper-100 pt-4" onSubmit={(e) => { e.preventDefault(); if (!(Number(bat.capacity_kwh) > 0)) return toast.error('Capacity must be > 0'); addBat.mutate() }}>
              <div className="flex-1"><Field label="Battery name" htmlFor="b-name"><input id="b-name" className="input" value={bat.name} onChange={(e) => setBat({ ...bat, name: e.target.value })} /></Field></div>
              <div className="w-32"><Field label="Capacity kWh" htmlFor="b-cap"><input id="b-cap" className="input" value={bat.capacity_kwh} onChange={(e) => setBat({ ...bat, capacity_kwh: e.target.value })} /></Field></div>
              <Button type="submit" variant="secondary" loading={addBat.isPending}>Add battery</Button>
            </form>
          )}
        </div>
      </Card>
    </div>
  )
}

export function CommunityDetailPage() {
  const id = Number(useParams().id)
  const { me } = useSession()
  const [tab, setTab] = useState<Tab>('energy')
  const q = useQuery({ queryKey: ['community', id], queryFn: () => api<Community>(`/communities/${id}`) })
  const role = me?.is_platform_admin ? 'platform_admin' : me?.memberships.find((m) => m.community_id === id)?.role
  const isAdmin = role === 'community_admin' || role === 'platform_admin'
  const canManage = isAdmin || role === 'energy_manager'
  if (q.isLoading) return <LoadingBlock rows={5} />
  if (q.error) return <ErrorState error={q.error} />
  const c = q.data!
  return (
    <div className="space-y-5">
      <PageHeader eyebrow={<div className="flex items-center gap-2"><Link to="/communities" className="text-xs text-emerald-700 hover:underline">← Communities</Link>{c.is_demo && <Badge tone="amber">Demo community · simulated data</Badge>}</div>}
        title={c.name} subtitle={`${c.code} · ${titleCase(c.community_type)} · ${c.city}${c.region ? `, ${c.region}` : ''} · ${c.num_units} units · ${fmtNum(c.solar_capacity_kw)} kW solar · grid zone ${c.grid_zone || '—'}`}
        actions={<Badge tone="green">Your role: {titleCase(role ?? 'none')}</Badge>} />
      {c.description && <p className="text-sm text-charcoal-600">{c.description}</p>}
      <Tabs value={tab} onChange={setTab} items={[{ value: 'energy', label: 'Energy history' }, { value: 'members', label: 'Members' }, { value: 'data', label: 'Data & assets' }, { value: 'settings', label: 'Settings' }]} />
      {tab === 'energy' && <EnergyTab id={id} />}
      {tab === 'members' && <MembersTab id={id} isAdmin={isAdmin} />}
      {tab === 'data' && <DataTab id={id} canManage={canManage} isAdmin={isAdmin} />}
      {tab === 'settings' && <SettingsForm community={c} editable={isAdmin} />}
    </div>
  )
}
