import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Circle, FlaskConical, XCircle } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { toast } from 'sonner'
import { api } from '@/api/client'
import type { Proposal, Trade } from '@/api/types'
import { ChainModeBadge, InfoNote, SimulatedNote, StatusBadge } from '@/components/ui/domain'
import { Badge, Button, Card, CardHeader, ErrorState, Field, LoadingBlock, Modal, PageHeader } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { cn, fmtDateTime, fmtKwh, fmtMoney, fmtNum, titleCase } from '@/lib/format'
import { FactorBars, ScoreRing } from './MatchCard'

const FLOW = ['accepted', 'awaiting_verification', 'verified', 'settlement_pending', 'settled']

export function TradeDetailPage() {
  const id = Number(useParams().id)
  const qc = useQueryClient()
  const { me } = useSession()
  const q = useQuery({ queryKey: ['trade', id], queryFn: () => api<Trade>(`/trades/${id}`) })
  const [verifyOpen, setVerifyOpen] = useState(false)
  const [delivered, setDelivered] = useState('')
  const [cancelOpen, setCancelOpen] = useState(false)
  const [reason, setReason] = useState('')
  const act = useMutation({
    mutationFn: (v: { path: string; body?: unknown }) => api<Trade>(`/trades/${id}/${v.path}`, { method: 'POST', body: v.body ?? {} }),
    onSuccess: (t) => { toast.success(`Trade is now ${titleCase(t.status)}`); qc.setQueryData(['trade', id], t); qc.invalidateQueries({ queryKey: ['market'] }); setVerifyOpen(false); setCancelOpen(false) },
    onError: (e: Error) => toast.error(e.message),
  })
  if (q.isLoading) return <LoadingBlock rows={6} />
  if (q.error) return <ErrorState error={q.error} />
  const t = q.data!
  const party = me?.is_platform_admin || me?.memberships.some((m) => [t.seller_community_id, t.buyer_community_id].includes(m.community_id) && ['community_admin', 'energy_manager'].includes(m.role))
  const idx = FLOW.indexOf(t.status)
  const terminal = ['cancelled', 'failed'].includes(t.status)
  return (
    <div className="space-y-5">
      <PageHeader eyebrow={<Link to="/marketplace?tab=trades" className="text-xs text-emerald-700 hover:underline">← Trades</Link>}
        title={`Trade ${t.reference}`} subtitle={`${t.seller_name} → ${t.buyer_name}`}
        actions={<><StatusBadge status={t.status} />{t.is_simulated && <Badge tone="amber"><FlaskConical className="h-3 w-3" />Contains simulated steps</Badge>}</>} />
      {t.is_simulated && <SimulatedNote>This trade includes simulated steps (demo community, simulated verification and/or simulated settlement). It is <b>not</b> a record of physical electricity delivery or a real payment.</SimulatedNote>}

      <Card className="p-5">
        <ol className="flex flex-wrap items-center gap-2" aria-label="Trade lifecycle">
          {FLOW.map((s, i) => {
            const done = !terminal && idx >= i
            return (
              <li key={s} className="flex items-center gap-2">
                {done ? <CheckCircle2 className="h-5 w-5 text-emerald-600" /> : <Circle className="h-5 w-5 text-paper-200" />}
                <span className={cn('text-sm', done ? 'font-medium text-forest-950' : 'text-charcoal-400')}>{titleCase(s)}</span>
                {i < FLOW.length - 1 && <span className="mx-1 h-px w-6 bg-paper-200" />}
              </li>
            )
          })}
          {terminal && <li className="flex items-center gap-2"><XCircle className="h-5 w-5 text-red-500" /><span className="text-sm font-medium text-red-700">{titleCase(t.status)}</span></li>}
        </ol>
        {party && !terminal && t.status !== 'settled' && (
          <div className="mt-5 flex flex-wrap gap-2 border-t border-paper-100 pt-4">
            {t.status === 'accepted' && <Button loading={act.isPending} onClick={() => act.mutate({ path: 'start-verification' })}>Request delivery verification</Button>}
            {t.status === 'awaiting_verification' && <Button loading={act.isPending} onClick={() => setVerifyOpen(true)}>Run verification</Button>}
            {t.status === 'verified' && <Button loading={act.isPending} onClick={() => act.mutate({ path: 'settlement/initiate' })}>Initiate settlement (simulated)</Button>}
            {t.status === 'settlement_pending' && <Button loading={act.isPending} onClick={() => act.mutate({ path: 'settlement/complete' })}>Confirm simulated settlement</Button>}
            {['accepted', 'awaiting_verification'].includes(t.status) && <Button variant="secondary" onClick={() => setCancelOpen(true)}>Cancel trade</Button>}
          </div>
        )}
      </Card>

      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Agreed terms" />
          <dl className="grid grid-cols-2 gap-4 p-5 text-sm md:grid-cols-3">
            <div><dt className="label">Energy</dt><dd className="num font-semibold">{fmtKwh(t.energy_kwh, 2)}</dd></div>
            <div><dt className="label">Price</dt><dd className="num font-semibold">{fmtMoney(t.price_per_kwh, t.currency, 2)}/kWh</dd></div>
            <div><dt className="label">Total value</dt><dd className="num font-semibold">{fmtMoney(t.total_value, t.currency, 2)}</dd></div>
            <div><dt className="label">Delivery start</dt><dd>{fmtDateTime(t.delivery_start)}</dd></div>
            <div><dt className="label">Delivery end</dt><dd>{fmtDateTime(t.delivery_end)}</dd></div>
            <div><dt className="label">Proposal</dt><dd><Link className="text-emerald-700 hover:underline" to={`/marketplace/proposals/${t.proposal_id}`}>#{t.proposal_id}</Link></dd></div>
            <div className="col-span-2 md:col-span-3"><dt className="label">Terms hash (SHA-256 of canonical terms)</dt><dd className="break-all font-mono text-xs">{t.terms_hash}</dd></div>
          </dl>
        </Card>
        <Card>
          <CardHeader title="Status history" />
          <ol className="space-y-3 p-5">{t.events?.map((e, i) => (
            <li key={i} className="text-sm"><div className="flex items-center gap-2"><StatusBadge status={e.to} />{e.is_simulated && <Badge tone="amber">simulated</Badge>}</div>
              <p className="mt-1 text-xs text-charcoal-600">{e.note}</p><p className="text-[11px] text-charcoal-400">{fmtDateTime(e.at)}</p></li>
          ))}</ol>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader title="Verification" subtitle="Meter-data checks when imported/live data exists for both parties; otherwise labelled simulation" />
          <div className="space-y-3 p-5 text-sm">
            {!t.verifications?.length && <p className="text-charcoal-500">Not verified yet.</p>}
            {t.verifications?.map((v) => (
              <div key={v.id} className="rounded-xl border border-paper-100 p-3">
                <div className="flex flex-wrap items-center gap-2"><Badge tone={v.is_simulated ? 'amber' : 'blue'}>{titleCase(v.method)}</Badge><Badge tone={v.passed ? 'green' : 'red'}>{v.passed ? 'Passed' : 'Failed'}</Badge><span className="num">{fmtKwh(v.delivered_kwh, 2)}</span></div>
                <p className="mt-2 text-xs text-charcoal-600">{String(v.evidence.note ?? '')}</p>
                <p className="mt-1 break-all font-mono text-[10px] text-charcoal-400">evidence {v.evidence_hash}</p>
              </div>
            ))}
          </div>
        </Card>
        <Card>
          <CardHeader title="Settlement & ledger" />
          <div className="space-y-3 p-5 text-sm">
            {t.settlements?.map((s) => (
              <div key={s.id} className="flex flex-wrap items-center gap-2"><Badge tone="amber">{titleCase(s.method)}</Badge><StatusBadge status={s.status} /><span className="num">{fmtMoney(s.amount, t.currency, 2)}</span><span className="text-xs text-charcoal-400">no provider reference (no money moved)</span></div>
            ))}
            {!t.settlements?.length && <p className="text-charcoal-500">No settlement yet.</p>}
            <div className="space-y-2 border-t border-paper-100 pt-3">
              {t.chain?.map((c) => (
                <div key={c.id} className="flex flex-wrap items-center gap-2 text-xs">
                  <ChainModeBadge mode={c.mode} /><span className="font-medium">{titleCase(c.event_type)}</span><StatusBadge status={c.status} />
                  {c.tx_hash ? <span className="font-mono">{c.tx_hash.slice(0, 12)}… blk {c.block_number ?? 'pending'}</span> : <span className="text-charcoal-400">no on-chain transaction</span>}
                  {c.error && <span className="text-red-600">{c.error.slice(0, 80)}</span>}
                </div>
              ))}
              <Link to="/blockchain" className="text-xs font-medium text-emerald-700 hover:underline">Open blockchain ledger →</Link>
            </div>
          </div>
        </Card>
      </div>

      <Modal open={verifyOpen} onClose={() => setVerifyOpen(false)} title="Run delivery verification">
        <div className="space-y-4">
          <InfoNote>If both communities have imported or live meter records for the delivery window, Gridly4 checks the seller's net export and the buyer's net import (method <b>meter_data</b>). Otherwise the verification is a <b>simulation</b> and is labelled as such; you may enter the delivered quantity to simulate (default: full delivery). Delivery below 98% fails the trade.</InfoNote>
          <Field label="Simulated delivered kWh (optional)" htmlFor="v-kwh" hint={`Agreed: ${fmtNum(t.energy_kwh, 2)} kWh`}><input id="v-kwh" className="input" inputMode="decimal" value={delivered} onChange={(e) => setDelivered(e.target.value)} /></Field>
          <div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => setVerifyOpen(false)}>Cancel</Button>
            <Button loading={act.isPending} onClick={() => act.mutate({ path: 'verify', body: delivered ? { delivered_kwh: Number(delivered) } : {} })}>Verify</Button></div>
        </div>
      </Modal>
      <Modal open={cancelOpen} onClose={() => setCancelOpen(false)} title="Cancel trade">
        <div className="space-y-4">
          <p className="text-sm text-charcoal-600">The agreed energy will be returned to the offer and requirement if their windows are still open.</p>
          <Field label="Reason" htmlFor="c-reason"><input id="c-reason" className="input" value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          <div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => setCancelOpen(false)}>Keep trade</Button><Button variant="danger" loading={act.isPending} onClick={() => act.mutate({ path: 'cancel', body: { reason } })}>Cancel trade</Button></div>
        </div>
      </Modal>
    </div>
  )
}

export function ProposalDetailPage() {
  const id = Number(useParams().id)
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['proposal', id], queryFn: () => api<Proposal>(`/proposals/${id}`) })
  const act = useMutation({ mutationFn: (a: string) => api<Proposal>(`/proposals/${id}/${a}`, { method: 'POST' }),
    onSuccess: (p) => { toast.success(`Proposal ${p.status}`); qc.setQueryData(['proposal', id], p); qc.invalidateQueries({ queryKey: ['market'] }) }, onError: (e: Error) => toast.error(e.message) })
  if (q.isLoading) return <LoadingBlock rows={5} />
  if (q.error) return <ErrorState error={q.error} />
  const p = q.data!
  const m = p.match_explanation
  return (
    <div className="space-y-5">
      <PageHeader eyebrow={<Link to="/marketplace?tab=proposals" className="text-xs text-emerald-700 hover:underline">← Proposals</Link>} title={`Proposal #${p.id}`} subtitle={`${p.seller_name} → ${p.buyer_name}`}
        actions={<><StatusBadge status={p.status} />{p.trade_id && <Link to={`/marketplace/trades/${p.trade_id}`}><Button variant="secondary">View trade {p.trade_reference}</Button></Link>}</>} />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader title="Proposed terms" />
          <dl className="grid grid-cols-2 gap-4 p-5 text-sm">
            <div><dt className="label">Energy</dt><dd className="num font-semibold">{fmtKwh(p.energy_kwh, 2)}</dd></div>
            <div><dt className="label">Price</dt><dd className="num font-semibold">{fmtNum(p.price_per_kwh, 2)}/kWh</dd></div>
            <div><dt className="label">Total</dt><dd className="num font-semibold">{fmtMoney(p.total_value)}</dd></div>
            <div><dt className="label">Window</dt><dd className="text-xs">{fmtDateTime(p.delivery_start)} – {fmtDateTime(p.delivery_end)}</dd></div>
            <div><dt className="label">Seller decision</dt><dd>{p.seller_decision ?? 'pending'}</dd></div>
            <div><dt className="label">Buyer decision</dt><dd>{p.buyer_decision ?? 'pending'}</dd></div>
            {p.message && <div className="col-span-2"><dt className="label">Message</dt><dd>{p.message}</dd></div>}
          </dl>
          {p.status === 'proposed' && (
            <div className="flex gap-2 border-t border-paper-100 p-4">
              {p.pending_my_decision ? <><Button loading={act.isPending} onClick={() => act.mutate('accept')}>Accept terms</Button><Button variant="secondary" onClick={() => act.mutate('reject')}>Reject</Button></>
                : <><span className="self-center text-sm text-charcoal-500">Waiting for the other community.</span><Button variant="ghost" onClick={() => act.mutate('cancel')}>Withdraw</Button></>}
            </div>
          )}
        </Card>
        <Card>
          <CardHeader title="Matching explanation" subtitle={m?.factors ? 'Score at the time the proposal was created' : 'Direct proposal on an offer (no requirement matched)'} />
          {m?.factors ? (
            <div className="space-y-4 p-5"><div className="flex items-center gap-3"><ScoreRing score={m.score ?? 0} /><p className="text-sm text-charcoal-600">{m.summary}</p></div><FactorBars m={m as never} />
              {!!m.limitations?.length && <ul className="list-disc pl-5 text-xs text-amber-800">{m.limitations.map((l) => <li key={l}>{l}</li>)}</ul>}</div>
          ) : <p className="p-5 text-sm text-charcoal-500">No match score was computed because this proposal was made directly against an offer.</p>}
        </Card>
      </div>
    </div>
  )
}
