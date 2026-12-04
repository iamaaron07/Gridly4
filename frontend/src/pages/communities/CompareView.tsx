import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '@/api/client'
import { axisProps, gridProps, tooltipStyle } from '@/components/charts/theme'
import { DataSourceBadge } from '@/components/ui/domain'
import { Card, CardHeader, EmptyState, ErrorState, LoadingBlock } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { axisLabel, cn, fmtKwh, fmtMoney, fmtNum } from '@/lib/format'

const PALETTE = ['#047857', '#1f2421', '#a3d12e', '#e0763a', '#0ea5a4', '#7c6fd6']

interface Row {
  id: number; name: string; community_type: string; is_demo: boolean; solar_capacity_kw: number; battery_capacity_kwh: number
  consumption_kwh: number; generation_kwh: number; surplus_kwh: number; deficit_kwh: number; estimated_savings: number | null
  cost_per_kwh: number | null; avoided_kg_co2: number | null; renewable_share_pct: number | null; trades: number; traded_kwh: number
  currency: string; data_sources: string[]; daily: { period: string; consumption_kwh: number; generation_kwh: number }[]
}

export function CompareView() {
  const { me, isAdmin } = useSession()
  const listQ = useQuery({ queryKey: ['communities', 'mine'], queryFn: () => api<{ id: number; name: string }[]>('/communities?scope=mine') })
  const options = listQ.data ?? me?.memberships.map((m) => ({ id: m.community_id, name: m.community_name })) ?? []
  const [sel, setSel] = useState<number[]>([])
  const [days, setDays] = useState(30)
  const ids = sel.length ? sel : options.slice(0, 3).map((o) => o.id)
  const q = useQuery({ queryKey: ['compare', ids, days], queryFn: () => api<{ communities: Row[] }>(`/communities/compare?ids=${ids.join(',')}&days=${days}`), enabled: ids.length > 0 })
  const toggle = (id: number) => setSel((s) => { const base = s.length ? s : ids; return base.includes(id) ? base.filter((x) => x !== id) : [...base, id].slice(0, 6) })
  if (options.length < 1) return <Card><EmptyState title="Join or create communities to compare them" /></Card>
  const rows = q.data?.communities ?? []
  const metrics: [string, (r: Row) => string][] = [
    ['Solar capacity', (r) => `${fmtNum(r.solar_capacity_kw)} kW`],
    ['Battery storage', (r) => (r.battery_capacity_kwh ? `${fmtNum(r.battery_capacity_kwh)} kWh` : '—')],
    ['Consumption (demand)', (r) => fmtKwh(r.consumption_kwh)],
    ['Generation', (r) => fmtKwh(r.generation_kwh)],
    ['Energy available (surplus)', (r) => fmtKwh(r.surplus_kwh)],
    ['Deficit', (r) => fmtKwh(r.deficit_kwh)],
    ['Estimated savings', (r) => fmtMoney(r.estimated_savings, r.currency)],
    ['Net cost per kWh', (r) => (r.cost_per_kwh === null ? '—' : fmtMoney(r.cost_per_kwh, r.currency, 2))],
    ['CO₂ avoided (est.)', (r) => `${fmtNum((r.avoided_kg_co2 ?? 0) / 1000, 1)} t`],
    ['Renewable share', (r) => `${r.renewable_share_pct ?? 0}%`],
    ['Trading activity', (r) => `${r.trades} trades · ${fmtKwh(r.traded_kwh)}`],
  ]
  const days_ = rows[0]?.daily.map((d, i) => ({ period: d.period, ...Object.fromEntries(rows.map((r) => [r.name, r.daily[i]?.consumption_kwh ?? null])) })) ?? []
  return (
    <div className="space-y-5">
      <Card className="p-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm text-charcoal-500">Compare ({isAdmin ? 'all communities' : 'communities you belong to'}):</span>
          {options.map((o) => (
            <button key={o.id} onClick={() => toggle(o.id)} aria-pressed={ids.includes(o.id)}
              className={cn('rounded-full border px-3 py-1 text-xs font-medium', ids.includes(o.id) ? 'border-forest-900 bg-forest-900 text-white' : 'border-paper-200 bg-white text-charcoal-600')}>{o.name}</button>
          ))}
          <select aria-label="Comparison period" className="input ml-auto w-auto py-1 text-xs" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {[7, 30, 90].map((d) => <option key={d} value={d}>Last {d} days of data</option>)}
          </select>
        </div>
      </Card>
      {q.isLoading ? <LoadingBlock /> : q.error ? <ErrorState error={q.error} /> : (
        <>
          <Card className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead><tr className="border-b border-paper-100 text-left">
                <th className="px-4 py-3 font-medium text-charcoal-500">Metric</th>
                {rows.map((r, i) => <th key={r.id} className="px-4 py-3"><div className="flex items-center gap-2 font-semibold"><span className="h-2.5 w-2.5 rounded-full" style={{ background: PALETTE[i] }} />{r.name}</div><div className="mt-1"><DataSourceBadge sources={r.data_sources} /></div></th>)}
              </tr></thead>
              <tbody>{metrics.map(([label, fn]) => (
                <tr key={label} className="border-b border-paper-100 last:border-0"><td className="px-4 py-2.5 text-charcoal-500">{label}</td>{rows.map((r) => <td key={r.id} className="num px-4 py-2.5 font-medium">{fn(r)}</td>)}</tr>
              ))}</tbody>
            </table>
          </Card>
          <div className="grid gap-5 lg:grid-cols-2">
            <Card>
              <CardHeader title="Historical daily consumption" />
              <div className="h-72 p-4"><ResponsiveContainer>
                <LineChart data={days_}><CartesianGrid {...gridProps} /><XAxis dataKey="period" {...axisProps} tickFormatter={(v) => axisLabel(v, 'daily')} minTickGap={24} /><YAxis {...axisProps} width={56} />
                  <Tooltip {...tooltipStyle} labelFormatter={(v) => axisLabel(String(v), 'daily')} formatter={(v: number) => fmtKwh(v)} /><Legend />
                  {rows.map((r, i) => <Line key={r.id} dataKey={r.name} stroke={PALETTE[i]} dot={false} strokeWidth={2} />)}
                </LineChart></ResponsiveContainer></div>
            </Card>
            <Card>
              <CardHeader title="Supply vs demand" subtitle="Surplus and deficit over the period" />
              <div className="h-72 p-4"><ResponsiveContainer>
                <BarChart data={rows.map((r) => ({ name: r.name.replace(' (Demo)', ''), surplus: r.surplus_kwh, deficit: r.deficit_kwh }))}>
                  <CartesianGrid {...gridProps} /><XAxis dataKey="name" {...axisProps} interval={0} tick={{ fontSize: 10 }} /><YAxis {...axisProps} width={56} />
                  <Tooltip {...tooltipStyle} formatter={(v: number) => fmtKwh(v)} /><Legend />
                  <Bar dataKey="surplus" name="Surplus" fill="#a3d12e" radius={[4, 4, 0, 0]} /><Bar dataKey="deficit" name="Deficit" fill="#e0763a" radius={[4, 4, 0, 0]} />
                </BarChart></ResponsiveContainer></div>
            </Card>
          </div>
        </>
      )}
    </div>
  )
}
