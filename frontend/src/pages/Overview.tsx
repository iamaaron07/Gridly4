import { useQuery } from '@tanstack/react-query'
import { ArrowRight, BatteryCharging, Leaf, PiggyBank, Store, Sun, TrendingUp, Zap } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Area, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '@/api/client'
import type { Community, Kpi, Match } from '@/api/types'
import { C, axisProps, gridProps, tooltipStyle } from '@/components/charts/theme'
import { NeedCommunity } from '@/components/NeedCommunity'
import { DataSourceBadge, InfoNote, Stat } from '@/components/ui/domain'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { fmtDateTime, fmtHour, fmtKwh, fmtMoney, fmtNum, titleCase } from '@/lib/format'

interface Dashboard {
  community: Community; my_role: string; data_as_of: string; data_sources: string[]
  current: { ts: string; consumption_kwh: number; generation_kwh: number; net_kwh: number } | null
  last_24h: { period: string; consumption_kwh: number; generation_kwh: number; net_kwh: number }[]
  batteries: { batteries: { id: number; name: string; capacity_kwh: number; current_soc_pct: number | null; estimated_available_kwh: number | null; data_source: string }[]; control_note: string }
  forecast: null | { demand_model: string; solar_model: string; generated_at: string; horizon_hours: number; data_basis: string; surplus_kwh: number; deficit_kwh: number; battery_need_kwh: number; peak_hours: { ts: string; demand: number }[]; rows: { ts: string; demand: number; solar: number; net: number }[] }
  finance_30d: Record<string, Kpi>
  carbon_30d: { avoided_kg_co2: number; renewable_kwh: number; renewable_share_pct: number; emission_factor: number }
  activity: { action: string; entity_type: string; entity_id: string | null; at: string; details: Record<string, unknown> }[]
  opportunities: Match[]
}

export function OverviewPage() {
  const { communityId, me } = useSession()
  const q = useQuery({ queryKey: ['dashboard', communityId], queryFn: () => api<Dashboard>(`/communities/${communityId}/dashboard`), enabled: !!communityId })
  if (!me?.memberships.length) return <NeedCommunity />
  if (q.isLoading) return <LoadingBlock rows={6} />
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d = q.data!
  const c = d.community
  const net = d.current?.net_kwh ?? 0
  const bat = d.batteries.batteries[0]
  const fin = d.finance_30d
  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={<div className="flex flex-wrap items-center gap-2"><Badge tone="green">{titleCase(c.community_type)}</Badge><span className="text-xs text-charcoal-500">{c.code} · {c.city} · zone {c.grid_zone || '—'}</span><DataSourceBadge sources={d.data_sources} /></div>}
        title={c.name}
        subtitle={<>Energy overview as of the latest reading, {fmtDateTime(d.data_as_of)} IST. {c.num_units} units · {fmtNum(c.solar_capacity_kw)} kW solar.</>}
        actions={<><Link to="/marketplace"><Button variant="lime"><Store className="h-4 w-4" />Open marketplace</Button></Link></>}
      />
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Stat label="Current consumption" value={fmtKwh(d.current?.consumption_kwh, 1)} sub={d.current ? `hour ending ${fmtHour(d.current.ts)}` : 'No readings'} icon={<Zap className="h-4 w-4" />} />
        <Stat label="Current solar" value={fmtKwh(d.current?.generation_kwh, 1)} sub={`${fmtNum(c.solar_capacity_kw)} kW installed`} icon={<Sun className="h-4 w-4" />} />
        <Stat accent label={net >= 0 ? 'Surplus now' : 'Deficit now'} value={fmtKwh(Math.abs(net), 1)} sub={net >= 0 ? 'Available to store or trade' : 'Drawn from grid / storage'} />
        <Stat label="Battery" value={bat ? `${fmtNum(bat.current_soc_pct, 0)}%` : '—'} sub={bat ? `${fmtKwh(bat.estimated_available_kwh)} usable · simulated` : 'No battery configured'} icon={<BatteryCharging className="h-4 w-4" />} />
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Last 24 hours & next 48 hours" subtitle="Actual consumption and generation, followed by the latest forecast" icon={<TrendingUp className="h-4 w-4" />}
            action={<Link to="/forecasting" className="text-xs font-medium text-emerald-700 hover:underline">Forecast details →</Link>} />
          <div className="h-72 p-4">
            {d.last_24h.length === 0 ? <EmptyState title="No recent readings" /> : (
              <ResponsiveContainer>
                <ComposedChart data={[
                  ...d.last_24h.map((r) => ({ t: r.period, consumption: r.consumption_kwh, generation: r.generation_kwh })),
                  ...(d.forecast?.rows ?? []).map((r) => ({ t: r.ts, fDemand: r.demand, fSolar: r.solar })),
                ]}>
                  <CartesianGrid {...gridProps} />
                  <XAxis dataKey="t" {...axisProps} tickFormatter={(v) => fmtHour(v).slice(7)} minTickGap={28} />
                  <YAxis {...axisProps} width={44} />
                  <Tooltip {...tooltipStyle} labelFormatter={(v) => fmtHour(String(v))} formatter={(v: number) => `${fmtNum(v, 1)} kWh`} />
                  <Legend />
                  <Area type="monotone" dataKey="generation" name="Solar (actual)" stroke={C.generation} fill={C.generation} fillOpacity={0.15} strokeWidth={2} />
                  <Line type="monotone" dataKey="consumption" name="Consumption (actual)" stroke={C.consumption} dot={false} strokeWidth={2} />
                  <Line type="monotone" dataKey="fSolar" name="Solar (forecast)" stroke={C.generation} strokeDasharray="5 4" dot={false} strokeWidth={2} />
                  <Line type="monotone" dataKey="fDemand" name="Demand (forecast)" stroke={C.consumption} strokeDasharray="5 4" dot={false} strokeWidth={1.5} />
                </ComposedChart>
              </ResponsiveContainer>
            )}
          </div>
          {d.forecast ? (
            <div className="grid grid-cols-2 gap-3 border-t border-paper-100 p-4 text-sm md:grid-cols-4">
              <div><div className="label">Forecast surplus</div><div className="num font-semibold">{fmtKwh(d.forecast.surplus_kwh)}</div></div>
              <div><div className="label">Forecast deficit</div><div className="num font-semibold">{fmtKwh(d.forecast.deficit_kwh)}</div></div>
              <div><div className="label">Peak demand</div><div className="num font-semibold">{d.forecast.peak_hours[0] ? fmtHour(d.forecast.peak_hours[0].ts) : '—'}</div></div>
              <div><div className="label">Models</div><div className="text-xs">{d.forecast.demand_model} / {d.forecast.solar_model}</div></div>
            </div>
          ) : <div className="border-t border-paper-100 p-4"><InfoNote>No forecast yet. <Link className="font-medium text-emerald-700" to="/forecasting">Generate one on the AI Forecasting page.</Link></InfoNote></div>}
        </Card>

        <Card>
          <CardHeader title="Trading opportunities" subtitle="Top explainable matches for this community" icon={<Store className="h-4 w-4" />} />
          <div className="divide-y divide-paper-100">
            {d.opportunities.length === 0 && <EmptyState title="No eligible matches right now" body="Publish an offer or requirement to start matching." action={<Link to="/marketplace"><Button size="sm" variant="secondary">Go to marketplace</Button></Link>} />}
            {d.opportunities.map((m) => {
              const buying = m.buyer_id === c.id
              return (
                <Link to="/marketplace?tab=matches" key={`${m.offer_id}-${m.requirement_id}`} className="block px-5 py-3 hover:bg-paper-50">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium">{buying ? `Buy from ${m.seller_name}` : `Sell to ${m.buyer_name}`}</span>
                    <span className="rounded-md bg-forest-900 px-1.5 py-0.5 font-mono text-xs text-lime-300">{m.score.toFixed(0)}</span>
                  </div>
                  <div className="mt-1 text-xs text-charcoal-500">{fmtKwh(m.matched_kwh)} at {fmtMoney(m.proposed_price_per_kwh, c.currency, 2)}/kWh · est. benefit {fmtMoney(buying ? m.buyer_benefit : m.seller_benefit, c.currency)}</div>
                </Link>
              )
            })}
          </div>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader title="Financial overview · 30 days" icon={<PiggyBank className="h-4 w-4" />} action={<Link to="/finance" className="text-xs font-medium text-emerald-700 hover:underline">Details →</Link>} />
          <dl className="space-y-2 p-5 text-sm">
            {['baseline_cost', 'optimised_cost', 'savings', 'trade_expenditure', 'trade_revenue'].map((k) => fin[k] && (
              <div key={k} className="flex justify-between gap-3"><dt className="text-charcoal-500">{fin[k].label}</dt><dd className="num font-medium">{fmtMoney(fin[k].value, c.currency)}</dd></div>
            ))}
            <p className="pt-2 text-[11px] text-charcoal-400">Estimates from readings × configured tariffs{d.data_sources.includes('simulated') ? ' using simulated demo data' : ''}.</p>
          </dl>
        </Card>
        <Card>
          <CardHeader title="Carbon impact · 30 days" icon={<Leaf className="h-4 w-4" />} action={<Link to="/carbon" className="text-xs font-medium text-emerald-700 hover:underline">Details →</Link>} />
          <div className="p-5">
            <div className="num font-display text-3xl font-semibold text-forest-950">{fmtNum((d.carbon_30d.avoided_kg_co2 ?? 0) / 1000, 1)} t CO₂</div>
            <p className="text-xs text-charcoal-500">estimated avoided · factor {d.carbon_30d.emission_factor} kg/kWh</p>
            <div className="mt-4 h-2 overflow-hidden rounded-full bg-paper-100"><div className="h-full bg-emerald-500" style={{ width: `${Math.min(100, d.carbon_30d.renewable_share_pct ?? 0)}%` }} /></div>
            <p className="mt-1 text-xs text-charcoal-500">{d.carbon_30d.renewable_share_pct}% of consumption met by own solar</p>
          </div>
        </Card>
        <Card>
          <CardHeader title="Recent activity" />
          <ul className="divide-y divide-paper-100">
            {d.activity.length === 0 && <li className="p-5 text-sm text-charcoal-500">No activity yet.</li>}
            {d.activity.map((a, i) => (
              <li key={i} className="flex items-center justify-between gap-2 px-5 py-2.5 text-sm">
                <span>{titleCase(a.action.replace('.', ' '))}</span><span className="text-xs text-charcoal-400">{fmtDateTime(a.at)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
      <Card className="p-4">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="text-charcoal-500">Next steps:</span>
          <Link to="/marketplace" className="inline-flex items-center gap-1 font-medium text-emerald-700 hover:underline">Publish surplus or a requirement <ArrowRight className="h-3 w-3" /></Link>
          <Link to="/assistant" className="inline-flex items-center gap-1 font-medium text-emerald-700 hover:underline">Ask the assistant <ArrowRight className="h-3 w-3" /></Link>
          <Link to="/battery" className="inline-flex items-center gap-1 font-medium text-emerald-700 hover:underline">Review battery schedule <ArrowRight className="h-3 w-3" /></Link>
        </div>
      </Card>
    </div>
  )
}
