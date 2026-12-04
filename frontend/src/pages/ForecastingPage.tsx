import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Play, TrendingUp } from 'lucide-react'
import { useState } from 'react'
import { Area, Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { toast } from 'sonner'
import { api } from '@/api/client'
import type { Forecast } from '@/api/types'
import { C, axisProps, gridProps, tooltipStyle } from '@/components/charts/theme'
import { NeedCommunity } from '@/components/NeedCommunity'
import { InfoNote, SimulatedNote, Stat } from '@/components/ui/domain'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader, Tabs } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { cn, fmtDateTime, fmtHour, fmtKwh, fmtNum, titleCase } from '@/lib/format'

type Target = 'demand' | 'solar'
interface Latest { forecast: Forecast | null; actual: { ts: string; value: number }[]; max_horizon_hours: number }
interface NetRes { available: boolean; rows?: { ts: string; demand: number; solar: number; net: number }[]; surplus_kwh?: number; deficit_kwh?: number; battery_need_kwh?: number; peak_hours?: { ts: string; demand: number }[] }

function ForecastPanel({ target, communityId }: { target: Target; communityId: number }) {
  const qc = useQueryClient()
  const [horizon, setHorizon] = useState(48)
  const [historyDays, setHistoryDays] = useState(7)
  const q = useQuery({ queryKey: ['forecast', communityId, target, historyDays], queryFn: () => api<Latest>('/forecasts/latest', { query: { community_id: communityId, target, history_days: historyDays } }) })
  const [holdout, setHoldout] = useState<Forecast['holdout'] | null>(null)
  const run = useMutation({
    mutationFn: () => api<Forecast>('/forecasts/run', { body: { community_id: communityId, target, horizon_hours: horizon } }),
    onSuccess: (f) => { toast.success(`${titleCase(target)} forecast generated with ${f.model_name}`); setHoldout(f.holdout ?? null); qc.invalidateQueries({ queryKey: ['forecast', communityId] }); qc.invalidateQueries({ queryKey: ['forecast-net'] }); qc.invalidateQueries({ queryKey: ['dashboard'] }) },
    onError: (e: Error) => toast.error(e.message),
  })
  const f = q.data?.forecast
  const data = f ? [
    ...(q.data!.actual.filter((a) => new Date(a.ts) < new Date(f.start_ts)).map((a) => ({ ts: a.ts, actual: a.value }))),
    ...f.points.map((p) => ({ ts: p.ts, predicted: p.value, band: [p.lower, p.upper], actual: q.data!.actual.find((a) => a.ts === p.ts)?.value })),
  ] : []
  const best = f?.evaluation?.candidates.reduce((a, b) => (b.mae < a.mae ? b : a))
  return (
    <div className="space-y-5">
      <Card className="p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div><label htmlFor={`h-${target}`} className="label">Horizon</label>
            <select id={`h-${target}`} className="input mt-1 w-36" value={horizon} onChange={(e) => setHorizon(Number(e.target.value))}>
              {[24, 48, 72, 168].map((h) => <option key={h} value={h}>{h} hours{h === 168 ? ' (7 days)' : ''}</option>)}</select></div>
          <div><label htmlFor={`hd-${target}`} className="label">History shown</label>
            <select id={`hd-${target}`} className="input mt-1 w-32" value={historyDays} onChange={(e) => setHistoryDays(Number(e.target.value))}>{[3, 7, 14].map((d) => <option key={d} value={d}>{d} days</option>)}</select></div>
          <Button loading={run.isPending} onClick={() => run.mutate()}><Play className="h-4 w-4" />{f ? 'Re-run forecast' : 'Generate forecast'}</Button>
          {f && <div className="ml-auto text-right text-xs text-charcoal-500">Model <b className="text-charcoal">{f.model_name}</b> v{f.model_version} · generated {fmtDateTime(f.generated_at)}<br />horizon {f.horizon_hours} h from {fmtDateTime(f.start_ts)}</div>}
        </div>
      </Card>
      {q.isLoading ? <LoadingBlock /> : q.error ? <ErrorState error={q.error} /> : !f ? (
        <Card><EmptyState icon={<TrendingUp className="h-6 w-6" />} title={`No ${target} forecast yet`} body="Generate one to train and evaluate candidate models on this community's history." /></Card>
      ) : (
        <>
          {f.data_basis !== 'historical' && <SimulatedNote>Trained on {f.data_basis === 'mixed' ? 'partly ' : ''}simulated demo data. Accuracy figures describe performance on that data, not on real meters.</SimulatedNote>}
          <Card>
            <CardHeader title={`${titleCase(target)} — actual vs forecast`} subtitle={f.interval ?? 'Shaded band: empirical ~80% interval from hold-out residuals'} />
            <div className="h-80 p-4"><ResponsiveContainer>
              <ComposedChart data={data}>
                <CartesianGrid {...gridProps} /><XAxis dataKey="ts" {...axisProps} tickFormatter={(v) => fmtHour(v).slice(0, 6)} minTickGap={40} /><YAxis {...axisProps} width={48} />
                <Tooltip {...tooltipStyle} labelFormatter={(v) => fmtHour(String(v))} formatter={(v: number | number[]) => Array.isArray(v) ? `${fmtNum(v[0], 1)}–${fmtNum(v[1], 1)} kWh` : `${fmtNum(v, 1)} kWh`} />
                <Legend />
                <Area dataKey="band" name="Interval" stroke="none" fill={C.band} fillOpacity={0.5} />
                <Line dataKey="actual" name="Actual" stroke={target === 'solar' ? C.generation : C.consumption} dot={false} strokeWidth={2} connectNulls={false} />
                <Line dataKey="predicted" name="Forecast" stroke={C.forecast} strokeDasharray="5 4" dot={false} strokeWidth={2} />
              </ComposedChart>
            </ResponsiveContainer></div>
          </Card>
          {f.evaluation && (
            <div className="grid gap-5 lg:grid-cols-[1fr_1.2fr]">
              <Card>
                <CardHeader title="Model evaluation" subtitle={`Hold-out ${fmtDateTime(f.evaluation.test_start)} – ${fmtDateTime(f.evaluation.test_end)} · ${f.evaluation.n_train} train / ${f.evaluation.n_test} test hours`} />
                <table className="w-full text-sm">
                  <thead><tr className="border-b border-paper-100 text-left text-xs text-charcoal-500"><th className="px-4 py-2">Candidate</th><th className="px-4 py-2">Type</th><th className="px-4 py-2 text-right">MAE</th><th className="px-4 py-2 text-right">RMSE</th><th className="px-4 py-2 text-right">MAPE</th></tr></thead>
                  <tbody>{f.evaluation.candidates.map((c) => (
                    <tr key={c.model} className={cn('border-b border-paper-100 last:border-0', c.model === f.model_name && 'bg-emerald-50/60')}>
                      <td className="px-4 py-2 font-medium">{c.model}{c.model === f.model_name && <Badge tone="green" className="ml-2">selected</Badge>}</td>
                      <td className="px-4 py-2 text-xs">{c.kind === 'ml' ? 'scikit-learn' : 'baseline'}</td>
                      <td className="num px-4 py-2 text-right">{fmtNum(c.mae, 2)}</td><td className="num px-4 py-2 text-right">{fmtNum(c.rmse, 2)}</td><td className="num px-4 py-2 text-right">{c.mape === null ? '—' : `${fmtNum(c.mape, 1)}%`}</td>
                    </tr>
                  ))}</tbody>
                </table>
                <div className="p-4"><InfoNote>Lowest hold-out MAE wins. The daily naive baseline uses the value 24 h earlier, which is only available for ≤24 h horizons, so it is excluded from selection for longer horizons. {best && best.model !== f.model_name ? `(${best.model} had lower MAE but was not eligible.)` : ''}</InfoNote></div>
              </Card>
              <Card>
                <CardHeader title="Hold-out week: actual vs predicted" subtitle={holdout ? 'From the run you just triggered' : 'Re-run the forecast to view the hold-out comparison'} />
                <div className="h-64 p-4">{holdout ? (
                  <ResponsiveContainer><ComposedChart data={holdout}><CartesianGrid {...gridProps} /><XAxis dataKey="ts" {...axisProps} tickFormatter={(v) => fmtHour(v).slice(0, 6)} minTickGap={40} /><YAxis {...axisProps} width={44} />
                    <Tooltip {...tooltipStyle} labelFormatter={(v) => fmtHour(String(v))} formatter={(v: number) => `${fmtNum(v, 1)} kWh`} /><Legend />
                    <Line dataKey="actual" name="Actual" stroke={C.consumption} dot={false} strokeWidth={1.5} /><Line dataKey="predicted" name="Predicted" stroke={C.forecast} dot={false} strokeWidth={1.5} strokeDasharray="4 3" /></ComposedChart></ResponsiveContainer>
                ) : <EmptyState title="Hold-out comparison is computed during a run" action={<Button size="sm" variant="secondary" onClick={() => run.mutate()} loading={run.isPending}>Re-run now</Button>} />}</div>
              </Card>
            </div>
          )}
        </>
      )}
    </div>
  )
}

function NetPanel({ communityId }: { communityId: number }) {
  const q = useQuery({ queryKey: ['forecast-net', communityId], queryFn: () => api<NetRes>('/forecasts/net', { query: { community_id: communityId } }) })
  if (q.isLoading) return <LoadingBlock />
  if (!q.data?.available) return <Card><EmptyState title="Surplus/deficit needs both forecasts" body="Generate a demand forecast and a solar forecast first." /></Card>
  const d = q.data
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Forecast surplus" value={fmtKwh(d.surplus_kwh)} sub="Available to store or offer" />
        <Stat label="Forecast deficit" value={fmtKwh(d.deficit_kwh)} sub="To source from grid, storage or trades" />
        <Stat label="Battery requirement" value={fmtKwh(d.battery_need_kwh)} sub="Deficit after the daily solar window" />
        <Stat accent label="Peak demand" value={d.peak_hours?.[0] ? fmtHour(d.peak_hours[0].ts) : '—'} sub={d.peak_hours?.[0] ? fmtKwh(d.peak_hours[0].demand, 1) : ''} />
      </div>
      <Card>
        <CardHeader title="Forecast surplus & deficit by hour" />
        <div className="h-80 p-4"><ResponsiveContainer>
          <ComposedChart data={d.rows?.map((r) => ({ ...r, surplus: Math.max(r.net, 0), deficit: Math.min(r.net, 0) }))}>
            <CartesianGrid {...gridProps} /><XAxis dataKey="ts" {...axisProps} tickFormatter={(v) => fmtHour(v).slice(0, 6)} minTickGap={40} /><YAxis {...axisProps} width={48} />
            <Tooltip {...tooltipStyle} labelFormatter={(v) => fmtHour(String(v))} formatter={(v: number) => `${fmtNum(v, 1)} kWh`} /><Legend />
            <Bar dataKey="surplus" name="Surplus" fill={C.surplus} /><Bar dataKey="deficit" name="Deficit" fill={C.deficit} />
            <Line dataKey="demand" name="Demand" stroke={C.consumption} dot={false} /><Line dataKey="solar" name="Solar" stroke={C.generation} dot={false} />
          </ComposedChart>
        </ResponsiveContainer></div>
      </Card>
    </div>
  )
}

export function ForecastingPage() {
  const { communityId, community } = useSession()
  const [tab, setTab] = useState<'demand' | 'solar' | 'net'>('demand')
  if (!communityId) return <NeedCommunity />
  return (
    <div className="space-y-5">
      <PageHeader title="AI Forecasting" subtitle={`Hourly demand and solar forecasts for ${community?.community_name}. Each run trains baseline and scikit-learn models (Random Forest, Gradient Boosting), evaluates them on the most recent week, and keeps the best by MAE.`} />
      <Tabs value={tab} onChange={setTab} items={[{ value: 'demand', label: 'Electricity demand' }, { value: 'solar', label: 'Solar generation' }, { value: 'net', label: 'Surplus / deficit' }]} />
      {tab === 'net' ? <NetPanel communityId={communityId} /> : <ForecastPanel key={tab} target={tab} communityId={communityId} />}
    </div>
  )
}
