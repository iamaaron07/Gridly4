import { useQuery } from '@tanstack/react-query'
import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '@/api/client'
import type { Kpi } from '@/api/types'
import { C, axisProps, gridProps, tooltipStyle } from '@/components/charts/theme'
import { GranularityPicker, RangePicker, SeriesToggle, rangeQuery, useRange, useSeriesToggle, type Granularity } from '@/components/Filters'
import { NeedCommunity } from '@/components/NeedCommunity'
import { DataSourceBadge, KpiCard, NatureBadge, SimulatedNote, Stat } from '@/components/ui/domain'
import { Card, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { axisLabel, fmtDateTime, fmtKwh, fmtMoney } from '@/lib/format'
import { Link } from 'react-router-dom'
import { useState } from 'react'

interface FinanceRes {
  empty: boolean; currency: string; kpis: Kpi[]; data_sources: string[]; assumptions: string[]; has_battery: boolean
  series: { period: string; baseline_cost: number; grid_cost: number; trade_expenditure: number; trade_revenue: number; export_revenue: number; net_cost: number; savings: number; consumption_kwh: number }[]
  projection: { next_30_days_cost: number; method: string; nature: string }
  trades: { id: number; reference: string; side: string; energy_kwh: number; value: number; status: string; is_simulated: boolean; delivery_start: string }[]
  range: { start: string; end: string }; totals: Record<string, number>
}

type SeriesKey = 'baseline_cost' | 'net_cost' | 'grid_cost' | 'trade_expenditure' | 'savings'
const SERIES: { key: SeriesKey; label: string; color: string }[] = [
  { key: 'baseline_cost', label: 'Baseline cost', color: C.baseline }, { key: 'net_cost', label: 'Net cost', color: C.money },
  { key: 'grid_cost', label: 'Grid cost', color: C.consumption }, { key: 'trade_expenditure', label: 'Trade spend', color: C.deficit },
  { key: 'savings', label: 'Savings', color: C.savings },
]

export function FinancePage() {
  const { communityId, community } = useSession()
  const { range, setRange } = useRange('90')
  const [g, setG] = useState<Granularity>('monthly')
  const toggles = useSeriesToggle<SeriesKey>(SERIES.map((s) => s.key))
  const anchor = useQuery({ queryKey: ['energy-anchor', communityId], enabled: !!communityId, queryFn: () => api<{ end: string }>(`/communities/${communityId}/energy`, { query: { granularity: 'monthly' } }) })
  const rq = rangeQuery(range, anchor.data?.end)
  const q = useQuery({ queryKey: ['finance', communityId, rq, g], enabled: !!communityId && !!anchor.data && (range.preset !== 'custom' || !!(rq.start && rq.end)),
    queryFn: () => api<FinanceRes>('/finance', { query: { community_id: communityId, granularity: g, ...rq } }) })
  if (!communityId) return <NeedCommunity />
  const d = q.data
  const k = Object.fromEntries((d?.kpis ?? []).map((x) => [x.key, x]))
  return (
    <div className="space-y-5">
      <PageHeader title="Financial Analytics" subtitle={`Costs, revenues and savings for ${community?.community_name}. Every figure shows its formula, its inputs and whether it is actual, estimated or simulated.`}
        actions={<div className="flex flex-wrap items-center gap-2"><RangePicker value={range} onChange={setRange} /><GranularityPicker value={g} onChange={setG} /></div>} />
      {q.isLoading || anchor.isLoading ? <LoadingBlock rows={6} /> : q.error ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : !d || d.empty ? <Card><EmptyState title="No energy data in this range" body="Import data or pick another range." /></Card> : (
        <>
          <div className="flex flex-wrap items-center gap-2 text-xs text-charcoal-500"><DataSourceBadge sources={d.data_sources} /><span>{fmtDateTime(d.range.start)} – {fmtDateTime(d.range.end)} · {fmtKwh(d.totals.consumption_kwh)} consumed · {fmtKwh(d.totals.generation_kwh)} generated</span></div>
          {d.data_sources.includes('simulated') && <SimulatedNote>These figures are calculated from simulated demo readings and simulated trades. No real payments have been processed.</SimulatedNote>}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {['savings', 'optimised_cost', 'baseline_cost', 'cost_per_kwh'].map((key) => k[key] && <KpiCard key={key} kpi={k[key]} currency={d.currency} />)}
          </div>
          <Card>
            <CardHeader title="Cost trends" subtitle="Toggle series; bars show savings vs baseline" action={<SeriesToggle items={SERIES} state={toggles} />} />
            <div className="h-80 p-4"><ResponsiveContainer>
              <ComposedChart data={d.series}>
                <CartesianGrid {...gridProps} /><XAxis dataKey="period" {...axisProps} tickFormatter={(v) => axisLabel(v, g)} minTickGap={20} /><YAxis {...axisProps} width={72} tickFormatter={(v) => fmtMoney(v, d.currency)} />
                <Tooltip {...tooltipStyle} labelFormatter={(v) => axisLabel(String(v), g)} formatter={(v: number) => fmtMoney(v, d.currency)} /><Legend />
                {toggles.has('savings') && <Bar dataKey="savings" name="Savings" fill={C.savings} radius={[4, 4, 0, 0]} />}
                {SERIES.filter((s) => s.key !== 'savings' && toggles.has(s.key)).map((s) => <Line key={s.key} dataKey={s.key} name={s.label} stroke={s.color} strokeWidth={2} dot={g === 'monthly'} />)}
              </ComposedChart>
            </ResponsiveContainer></div>
          </Card>
          <div className="grid gap-5 lg:grid-cols-3">
            <div className="grid gap-4 sm:grid-cols-2 lg:col-span-2">
              {['grid_cost', 'trade_expenditure', 'trade_revenue', 'export_revenue'].map((key) => k[key] && <KpiCard key={key} kpi={k[key]} currency={d.currency} />)}
            </div>
            <div className="space-y-4">
              <Stat accent label="Projected next 30 days" value={fmtMoney(d.projection.next_30_days_cost, d.currency)} sub={d.projection.method} />
              <Card className="p-4"><div className="label mb-2">Assumptions</div><ul className="list-disc space-y-1 pl-4 text-xs text-charcoal-600">{d.assumptions.map((a) => <li key={a}>{a}</li>)}</ul></Card>
            </div>
          </div>
          <Card>
            <CardHeader title="Community trades in this period" subtitle="Trade values contribute to expenditure (buy) or revenue (sell)" />
            {d.trades.length === 0 ? <EmptyState title="No trades in this period" /> : (
              <table className="w-full text-sm"><thead><tr className="border-b border-paper-100 text-left text-xs text-charcoal-500"><th className="px-4 py-2">Trade</th><th className="px-4 py-2">Side</th><th className="px-4 py-2">Energy</th><th className="px-4 py-2">Value</th><th className="px-4 py-2">Nature</th><th className="px-4 py-2">Status</th></tr></thead>
                <tbody>{d.trades.map((t) => (
                  <tr key={t.id} className="border-b border-paper-100 last:border-0"><td className="px-4 py-2"><Link to={`/marketplace/trades/${t.id}`} className="font-mono text-xs text-emerald-700 hover:underline">{t.reference}</Link></td>
                    <td className="px-4 py-2 capitalize">{t.side}</td><td className="num px-4 py-2">{fmtKwh(t.energy_kwh, 1)}</td><td className="num px-4 py-2">{fmtMoney(t.value, d.currency)}</td>
                    <td className="px-4 py-2"><NatureBadge nature={t.is_simulated ? 'simulated' : 'estimated'} /></td><td className="px-4 py-2 text-xs">{t.status.replace(/_/g, ' ')}</td></tr>
                ))}</tbody></table>
            )}
          </Card>
        </>
      )}
    </div>
  )
}
