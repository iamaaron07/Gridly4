import { useQuery } from '@tanstack/react-query'
import { BatteryCharging, Zap } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '@/api/client'
import { C, axisProps, gridProps, tooltipStyle } from '@/components/charts/theme'
import { NeedCommunity } from '@/components/NeedCommunity'
import { InfoNote, SimulatedNote, Stat } from '@/components/ui/domain'
import { Button, Card, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { fmtDateTime, fmtHour, fmtKwh, fmtNum } from '@/lib/format'

interface BatteryRes {
  batteries: { id: number; name: string; capacity_kwh: number; max_charge_kw: number; max_discharge_kw: number; round_trip_efficiency: number; min_soc_pct: number; data_source: string; hardware_control_enabled: boolean; current_soc_pct: number | null; as_of: string | null; estimated_available_kwh: number | null; period_charge_kwh: number; period_discharge_kwh: number; observed_efficiency: number | null; equivalent_full_cycles: number; history: { ts: string; soc_pct: number; charge_kwh: number; discharge_kwh: number }[] }[]
  is_simulated: boolean | null; control_note: string; range: { start: string; end: string }
}
interface Schedule { available: boolean; reason?: string; battery?: string; current_soc_pct?: number; charge_windows?: { ts: string; kwh: number; reason: string }[]; discharge_windows?: { ts: string; kwh: number; reason: string }[]; energy_to_store_kwh?: number; energy_to_discharge_kwh?: number; deficit_covered_pct?: number | null; should_store_surplus?: boolean; explanation?: string; forecast_generated_at?: string; engine?: string }

export function BatteryPage() {
  const { communityId, community } = useSession()
  const [days, setDays] = useState(3)
  const anchor = useQuery({ queryKey: ['energy-anchor', communityId], enabled: !!communityId, queryFn: () => api<{ end: string }>(`/communities/${communityId}/energy`, { query: { granularity: 'monthly' } }) })
  const end = anchor.data?.end
  const start = end ? new Date(new Date(end).getTime() - days * 86400_000).toISOString() : undefined
  const q = useQuery({ queryKey: ['battery', communityId, days, end], enabled: !!communityId && !!end, queryFn: () => api<BatteryRes>('/battery', { query: { community_id: communityId, start, end } }) })
  const s = useQuery({ queryKey: ['battery-schedule', communityId], enabled: !!communityId, queryFn: () => api<Schedule>('/battery/schedule', { query: { community_id: communityId } }) })
  if (!communityId) return <NeedCommunity />
  const b = q.data?.batteries[0]
  return (
    <div className="space-y-5">
      <PageHeader title="Battery Management" subtitle={`Storage state, history and recommended charge/discharge windows for ${community?.community_name}.`}
        actions={<select aria-label="History window" className="input w-36" value={days} onChange={(e) => setDays(Number(e.target.value))}>{[1, 3, 7, 14].map((d) => <option key={d} value={d}>Last {d} day{d > 1 ? 's' : ''}</option>)}</select>} />
      <SimulatedNote>Battery behaviour is modelled by Gridly4 (self-consumption dispatch). No physical battery is connected or controlled; schedules are recommendations for your operator.</SimulatedNote>
      {q.isLoading || anchor.isLoading ? <LoadingBlock rows={5} /> : q.error ? <ErrorState error={q.error} /> : !b ? (
        <Card><EmptyState icon={<BatteryCharging className="h-6 w-6" />} title="No battery configured" body="Add a battery on the community's Data & assets tab to model storage." action={<Link to={`/communities/${communityId}`}><Button size="sm" variant="secondary">Open community</Button></Link>} /></Card>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-5">
            <Stat accent label="State of charge" value={`${fmtNum(b.current_soc_pct, 0)}%`} sub={`as of ${fmtDateTime(b.as_of)}`} />
            <Stat label="Capacity" value={fmtKwh(b.capacity_kwh)} sub={`±${fmtNum(b.max_charge_kw)} kW · min SoC ${b.min_soc_pct}%`} />
            <Stat label="Usable energy now" value={fmtKwh(b.estimated_available_kwh, 1)} sub="above min SoC, after discharge losses" />
            <Stat label="Efficiency" value={`${fmtNum(b.round_trip_efficiency * 100, 0)}%`} sub={b.observed_efficiency ? `observed ${fmtNum(b.observed_efficiency * 100, 0)}% in period` : 'configured round-trip'} />
            <Stat label="Throughput" value={fmtKwh(b.period_discharge_kwh)} sub={`${fmtNum(b.equivalent_full_cycles, 2)} full cycles · ${days}d`} />
          </div>
          <Card>
            <CardHeader title="Charge / discharge pattern" subtitle={`${fmtDateTime(q.data!.range.start)} – ${fmtDateTime(q.data!.range.end)}`} />
            <div className="h-80 p-4"><ResponsiveContainer>
              <ComposedChart data={b.history}>
                <CartesianGrid {...gridProps} /><XAxis dataKey="ts" {...axisProps} tickFormatter={(v) => fmtHour(v).slice(0, 6)} minTickGap={40} />
                <YAxis yAxisId="kwh" {...axisProps} width={44} /><YAxis yAxisId="soc" orientation="right" domain={[0, 100]} {...axisProps} width={36} tickFormatter={(v) => `${v}%`} />
                <Tooltip {...tooltipStyle} labelFormatter={(v) => fmtHour(String(v))} formatter={(v: number, n) => (n === 'SoC' ? `${fmtNum(v, 0)}%` : `${fmtNum(Math.abs(v), 1)} kWh`)} /><Legend />
                <Bar yAxisId="kwh" dataKey="charge_kwh" name="Charge" fill={C.generation} />
                <Bar yAxisId="kwh" dataKey="discharge_kwh" name="Discharge" fill={C.deficit} />
                <Line yAxisId="soc" dataKey="soc_pct" name="SoC" stroke={C.battery} dot={false} strokeWidth={2} />
              </ComposedChart>
            </ResponsiveContainer></div>
          </Card>
        </>
      )}
      <Card>
        <CardHeader title="Suggested schedule from the latest forecast" icon={<Zap className="h-4 w-4" />} subtitle={s.data?.forecast_generated_at ? `Forecast generated ${fmtDateTime(s.data.forecast_generated_at)} · ${s.data.engine}` : undefined} />
        {s.isLoading ? <LoadingBlock /> : !s.data?.available ? <EmptyState title="No schedule available" body={s.data?.reason} action={<Link to="/forecasting"><Button size="sm" variant="secondary">Go to forecasting</Button></Link>} /> : (
          <div className="space-y-4 p-5">
            <div className="grid gap-4 sm:grid-cols-3 text-sm">
              <div><div className="label">Recommendation</div><div className="font-semibold">{s.data.should_store_surplus ? 'Store forecast surplus for evening use' : 'Little to gain from storing now'}</div></div>
              <div><div className="label">Store / discharge</div><div className="num font-semibold">{fmtKwh(s.data.energy_to_store_kwh, 1)} / {fmtKwh(s.data.energy_to_discharge_kwh, 1)}</div></div>
              <div><div className="label">Deficit covered</div><div className="num font-semibold">{s.data.deficit_covered_pct === null ? '—' : `${s.data.deficit_covered_pct}%`}</div></div>
            </div>
            <InfoNote>{s.data.explanation}</InfoNote>
            <div className="grid gap-4 md:grid-cols-2">
              {(['charge_windows', 'discharge_windows'] as const).map((k) => (
                <div key={k}><div className="label mb-2">{k === 'charge_windows' ? 'Charge windows' : 'Discharge windows'}</div>
                  {(s.data![k] ?? []).length === 0 ? <p className="text-sm text-charcoal-400">None</p> : (
                    <ul className="space-y-1">{s.data![k]!.map((w) => <li key={w.ts} className="flex justify-between gap-3 rounded-lg bg-paper-50 px-3 py-1.5 text-xs"><span className="font-medium">{fmtHour(w.ts)}</span><span className="text-charcoal-500">{w.reason}</span><span className="num font-semibold">{fmtKwh(w.kwh, 1)}</span></li>)}</ul>)}
                </div>
              ))}
            </div>
          </div>
        )}
      </Card>
    </div>
  )
}
