import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Save } from 'lucide-react'
import { useState } from 'react'
import { Area, Bar, BarChart, CartesianGrid, ComposedChart, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { toast } from 'sonner'
import { api } from '@/api/client'
import { C, axisProps, gridProps, tooltipStyle } from '@/components/charts/theme'
import { GranularityPicker, RangePicker, rangeQuery, useRange, type Granularity } from '@/components/Filters'
import { NeedCommunity } from '@/components/NeedCommunity'
import { DataSourceBadge, Stat } from '@/components/ui/domain'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { axisLabel, fmtDateTime, fmtKwh, fmtNum } from '@/lib/format'

interface CarbonRes {
  empty: boolean; avoided_kg_co2: number; renewable_kwh: number; self_consumed_kwh: number; renewable_share_pct: number; solar_coverage_pct: number
  shared_kwh: number; shared_trades: number; shared_avoided_kg_co2: number; emission_factor: number; factor_source: string; data_sources: string[]
  series: { period: string; renewable_kwh: number; avoided_kg_co2: number; renewable_share_pct: number; cumulative_avoided_kg_co2: number }[]
  assumptions: string[]; verified: boolean; range: { start: string; end: string }
  snapshots: { id: number; period_start: string; period_end: string; avoided_kg_co2: number; emission_factor: number; created_at: string; verified: boolean }[]
}

export function CarbonPage() {
  const { communityId, community, canTrade } = useSession()
  const qc = useQueryClient()
  const { range, setRange } = useRange('30')
  const [g, setG] = useState<Granularity>('daily')
  const anchor = useQuery({ queryKey: ['energy-anchor', communityId], enabled: !!communityId, queryFn: () => api<{ end: string }>(`/communities/${communityId}/energy`, { query: { granularity: 'monthly' } }) })
  const rq = rangeQuery(range, anchor.data?.end)
  const q = useQuery({ queryKey: ['carbon', communityId, rq, g], enabled: !!communityId && !!anchor.data && (range.preset !== 'custom' || !!(rq.start && rq.end)),
    queryFn: () => api<CarbonRes>('/carbon', { query: { community_id: communityId, granularity: g, ...rq } }) })
  const cmp = useQuery({ queryKey: ['carbon-compare'], queryFn: () => api<{ community_id: number; name: string; avoided_kg_co2: number; renewable_share_pct: number; per_unit_kg: number }[]>('/carbon/compare') })
  const snap = useMutation({ mutationFn: () => api('/carbon/snapshot', { method: 'POST', query: { community_id: communityId, ...rq } }), onSuccess: () => { toast.success('Snapshot saved (unverified estimate)'); qc.invalidateQueries({ queryKey: ['carbon'] }) }, onError: (e: Error) => toast.error(e.message) })
  if (!communityId) return <NeedCommunity />
  const d = q.data
  return (
    <div className="space-y-5">
      <PageHeader title="Carbon Intelligence" subtitle={`Estimated emissions avoided by ${community?.community_name}'s solar generation. Estimates only — not certified carbon credits.`}
        actions={<div className="flex flex-wrap items-center gap-2"><RangePicker value={range} onChange={setRange} /><GranularityPicker value={g} onChange={setG} />
          <Button variant="secondary" disabled={!canTrade || !d || d.empty} loading={snap.isPending} onClick={() => snap.mutate()}><Save className="h-4 w-4" />Save snapshot</Button></div>} />
      {q.isLoading || anchor.isLoading ? <LoadingBlock rows={5} /> : q.error ? <ErrorState error={q.error} /> : !d || d.empty ? <Card><EmptyState title="No data in this range" /></Card> : (
        <>
          <div className="flex flex-wrap items-center gap-2 text-xs text-charcoal-500"><DataSourceBadge sources={d.data_sources} /><Badge tone="neutral">Unverified estimate</Badge><span>{fmtDateTime(d.range.start)} – {fmtDateTime(d.range.end)}</span></div>
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <Stat accent label="CO₂ avoided (est.)" value={`${fmtNum(d.avoided_kg_co2 / 1000, 2)} t`} sub={`${fmtKwh(d.renewable_kwh)} × ${d.emission_factor} kg/kWh`} />
            <Stat label="Renewable utilisation" value={`${d.renewable_share_pct}%`} sub={`${fmtKwh(d.self_consumed_kwh)} self-consumed`} />
            <Stat label="Solar coverage" value={`${d.solar_coverage_pct}%`} sub="generation ÷ consumption" />
            <Stat label="Shared with communities" value={fmtKwh(d.shared_kwh)} sub={`${d.shared_trades} verified+ sale(s) · ${fmtNum(d.shared_avoided_kg_co2, 0)} kg (already counted)`} />
          </div>
          <Card>
            <CardHeader title="Carbon reduction trend" />
            <div className="h-80 p-4"><ResponsiveContainer>
              <ComposedChart data={d.series}>
                <CartesianGrid {...gridProps} /><XAxis dataKey="period" {...axisProps} tickFormatter={(v) => axisLabel(v, g)} minTickGap={20} />
                <YAxis yAxisId="a" {...axisProps} width={52} /><YAxis yAxisId="b" orientation="right" {...axisProps} width={60} />
                <Tooltip {...tooltipStyle} labelFormatter={(v) => axisLabel(String(v), g)} formatter={(v: number) => `${fmtNum(v, 1)} kg`} /><Legend />
                <Bar yAxisId="a" dataKey="avoided_kg_co2" name="Avoided per period" fill={C.carbon} radius={[3, 3, 0, 0]} />
                <Area yAxisId="b" dataKey="cumulative_avoided_kg_co2" name="Cumulative" stroke={C.surplus} fill={C.surplus} fillOpacity={0.15} />
              </ComposedChart>
            </ResponsiveContainer></div>
          </Card>
          <div className="grid gap-5 lg:grid-cols-2">
            <Card>
              <CardHeader title="Community environmental performance" subtitle="Communities you can access, same period length" />
              <div className="h-64 p-4">{cmp.data?.length ? (
                <ResponsiveContainer><BarChart data={cmp.data.map((x) => ({ ...x, name: x.name.replace(' (Demo)', ''), t: x.avoided_kg_co2 / 1000 }))} layout="vertical" margin={{ left: 40 }}>
                  <CartesianGrid {...gridProps} horizontal={false} vertical /><XAxis type="number" {...axisProps} /><YAxis type="category" dataKey="name" {...axisProps} width={140} tick={{ fontSize: 11 }} />
                  <Tooltip {...tooltipStyle} formatter={(v: number) => `${fmtNum(v, 2)} t`} /><Bar dataKey="t" name="t CO₂ avoided" fill={C.carbon} radius={[0, 4, 4, 0]} /></BarChart></ResponsiveContainer>
              ) : <EmptyState title="No comparison data" />}</div>
            </Card>
            <Card>
              <CardHeader title="Method & assumptions" />
              <div className="space-y-3 p-5 text-sm">
                <ul className="list-disc space-y-1 pl-4 text-xs text-charcoal-600">{d.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
                <div className="rounded-lg bg-paper-50 p-3 text-xs"><b>Emission factor source:</b> {d.factor_source}</div>
                <div><div className="label mb-1">Saved snapshots</div>{d.snapshots.length === 0 ? <p className="text-xs text-charcoal-400">None yet.</p> : d.snapshots.map((s) => (
                  <div key={s.id} className="flex justify-between text-xs"><span>{fmtDateTime(s.period_start)} – {fmtDateTime(s.period_end)}</span><span className="num">{fmtNum(s.avoided_kg_co2, 0)} kg · {s.verified ? 'verified' : 'unverified'}</span></div>))}</div>
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  )
}
