import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDownToLine, ArrowUpFromLine, Leaf, Search, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { toast } from 'sonner'
import { api } from '@/api/client'
import type { Match, Offer, Proposal, Requirement, Trade } from '@/api/types'
import { axisProps, gridProps, tooltipStyle } from '@/components/charts/theme'
import { NeedCommunity } from '@/components/NeedCommunity'
import { InfoNote, Stat, StatusBadge } from '@/components/ui/domain'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, LoadingBlock, Modal, PageHeader, Tabs } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { axisLabel, cn, fmtDateTime, fmtKwh, fmtMoney, fmtNum, titleCase } from '@/lib/format'
import { OfferModal, ProposalModal, RequirementModal } from './ListingForms'
import { MatchCard } from './MatchCard'

type Tab = 'offers' | 'requirements' | 'matches' | 'proposals' | 'trades'

interface Summary { open_offers: number; open_supply_kwh: number; avg_ask: number; open_requirements: number; open_demand_kwh: number; avg_bid_max: number; trades_by_status: Record<string, { count: number; kwh: number }>; volume_by_day: { day: string; kwh: number; value: number; trades: number }[] }
interface MatchesRes { engine: string; method: string; weights: Record<string, number>; matches: Match[] }

function useListFilters() {
  const [f, setF] = useState({ status: 'open', mine: false, min_kwh: '', max_price: '', renewable: '', q: '' })
  return { f, setF }
}

function ListingFilters({ f, setF, offers }: ReturnType<typeof useListFilters> & { offers?: boolean }) {
  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-paper-100 px-4 py-3">
      <div className="relative"><Search className="absolute left-2.5 top-2.5 h-4 w-4 text-charcoal-300" /><input aria-label="Search community" className="input w-48 pl-8" placeholder="Community…" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} /></div>
      <select aria-label="Status" className="input w-32" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>
        {['open', 'draft', 'matched', 'closed', 'cancelled', ''].map((s) => <option key={s} value={s}>{s ? titleCase(s) : 'All statuses'}</option>)}
      </select>
      <input aria-label="Minimum kWh" className="input w-28" placeholder="Min kWh" inputMode="decimal" value={f.min_kwh} onChange={(e) => setF({ ...f, min_kwh: e.target.value })} />
      {offers && <input aria-label="Maximum price" className="input w-28" placeholder="Max price" inputMode="decimal" value={f.max_price} onChange={(e) => setF({ ...f, max_price: e.target.value })} />}
      {offers && <select aria-label="Renewable" className="input w-36" value={f.renewable} onChange={(e) => setF({ ...f, renewable: e.target.value })}><option value="">Any source</option><option value="true">Renewable only</option><option value="false">Non-renewable</option></select>}
      <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" className="accent-emerald-600" checked={f.mine} onChange={(e) => setF({ ...f, mine: e.target.checked })} />My communities</label>
    </div>
  )
}

function OffersTab({ onPropose }: { onPropose: (o: Offer) => void }) {
  const { communityId, canTrade } = useSession()
  const qc = useQueryClient()
  const lf = useListFilters()
  const { f } = lf
  const q = useQuery({ queryKey: ['market', 'offers', f.status, f.mine, f.min_kwh, f.max_price, f.renewable], queryFn: () => api<Offer[]>('/marketplace/offers', { query: { status: f.status, mine: f.mine, min_kwh: f.min_kwh, max_price: f.max_price, renewable: f.renewable } }) })
  const [matchFor, setMatchFor] = useState<Offer | null>(null)
  const upd = useMutation({ mutationFn: (v: { id: number; status: string }) => api(`/marketplace/offers/${v.id}`, { method: 'PATCH', body: { status: v.status } }), onSuccess: () => { toast.success('Offer updated'); qc.invalidateQueries({ queryKey: ['market'] }) }, onError: (e: Error) => toast.error(e.message) })
  const rows = (q.data ?? []).filter((o) => !f.q || o.community_name.toLowerCase().includes(f.q.toLowerCase()))
  return (
    <Card>
      <ListingFilters {...lf} offers />
      {q.isLoading ? <LoadingBlock /> : q.error ? <ErrorState error={q.error} /> : rows.length === 0 ? <EmptyState title="No offers match these filters" /> : (
        <div className="overflow-x-auto"><table className="w-full min-w-[860px] text-sm">
          <thead><tr className="border-b border-paper-100 text-left text-xs text-charcoal-500"><th className="px-4 py-2">Seller community</th><th className="px-4 py-2">Available</th><th className="px-4 py-2">Price /kWh</th><th className="px-4 py-2">Window (IST)</th><th className="px-4 py-2">Status</th><th className="px-4 py-2 text-right">Actions</th></tr></thead>
          <tbody>{rows.map((o) => (
            <tr key={o.id} className={cn('border-b border-paper-100 last:border-0', o.is_mine && 'bg-lime-300/10')}>
              <td className="px-4 py-3"><div className="font-medium">{o.community_name}</div><div className="text-xs text-charcoal-500">{titleCase(o.community_type)} · {o.city} · {o.grid_zone}</div>
                <div className="mt-1 flex gap-1">{o.renewable && <Badge tone="green"><Leaf className="h-3 w-3" />Renewable</Badge>}{o.is_demo && <Badge tone="amber">Demo</Badge>}{o.is_mine && <Badge tone="lime">Yours</Badge>}</div></td>
              <td className="num px-4 py-3"><div className="font-semibold">{fmtKwh(o.remaining_kwh)}</div><div className="text-xs text-charcoal-400">of {fmtKwh(o.energy_kwh)}</div></td>
              <td className="num px-4 py-3"><div className="font-semibold">{fmtNum(o.price_per_kwh, 2)}</div>{o.min_price_per_kwh && <div className="text-xs text-charcoal-400">min {fmtNum(o.min_price_per_kwh, 2)}</div>}</td>
              <td className="px-4 py-3 text-xs">{fmtDateTime(o.window_start)}<br />→ {fmtDateTime(o.window_end)}</td>
              <td className="px-4 py-3"><StatusBadge status={o.status} /></td>
              <td className="px-4 py-3 text-right"><div className="flex justify-end gap-1.5">
                <Button size="sm" variant="ghost" onClick={() => setMatchFor(o)}>Matches</Button>
                {!o.is_mine && o.status === 'open' && <Button size="sm" disabled={!canTrade || !communityId} title={canTrade ? '' : 'Requires energy manager role'} onClick={() => onPropose(o)}>Propose</Button>}
                {o.is_mine && o.status === 'draft' && <Button size="sm" onClick={() => upd.mutate({ id: o.id, status: 'open' })}>Publish</Button>}
                {o.is_mine && ['open', 'draft'].includes(o.status) && <Button size="sm" variant="secondary" onClick={() => upd.mutate({ id: o.id, status: 'cancelled' })}>Cancel</Button>}
              </div></td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
      {matchFor && <MatchesModal title={`Requirements matching ${matchFor.community_name}'s offer`} query={{ offer_id: matchFor.id }} onClose={() => setMatchFor(null)} />}
    </Card>
  )
}

function MatchesModal({ title, query, onClose, onPropose }: { title: string; query: Record<string, number>; onClose: () => void; onPropose?: (m: Match) => void }) {
  const { communityId } = useSession()
  const q = useQuery({ queryKey: ['market', 'matches', query, 'all'], queryFn: () => api<MatchesRes>('/marketplace/matches', { query: { ...query, include_ineligible: true } }) })
  return (
    <Modal open onClose={onClose} title={title} wide>
      {q.isLoading ? <LoadingBlock /> : q.error ? <ErrorState error={q.error} /> : (
        <div className="space-y-3">
          <InfoNote>{q.data!.method} Ineligible pairs are shown with the constraint that blocked them.</InfoNote>
          {q.data!.matches.length === 0 && <EmptyState title="No counterparties to evaluate yet" />}
          {q.data!.matches.map((m) => <MatchCard key={`${m.offer_id}-${m.requirement_id}`} m={m} perspective={communityId} onPropose={onPropose ? (x) => { onClose(); onPropose(x) } : undefined} />)}
        </div>
      )}
    </Modal>
  )
}

function RequirementsTab({ onProposeMatch }: { onProposeMatch: (m: Match) => void }) {
  const qc = useQueryClient()
  const lf = useListFilters()
  const { f } = lf
  const { canTrade } = useSession()
  const q = useQuery({ queryKey: ['market', 'reqs', f.status, f.mine, f.min_kwh], queryFn: () => api<Requirement[]>('/marketplace/requirements', { query: { status: f.status, mine: f.mine, min_kwh: f.min_kwh } }) })
  const [matchFor, setMatchFor] = useState<Requirement | null>(null)
  const upd = useMutation({ mutationFn: (v: { id: number; status: string }) => api(`/marketplace/requirements/${v.id}`, { method: 'PATCH', body: { status: v.status } }), onSuccess: () => { toast.success('Requirement updated'); qc.invalidateQueries({ queryKey: ['market'] }) }, onError: (e: Error) => toast.error(e.message) })
  const rows = (q.data ?? []).filter((r) => !f.q || r.community_name.toLowerCase().includes(f.q.toLowerCase()))
  return (
    <Card>
      <ListingFilters {...lf} />
      {q.isLoading ? <LoadingBlock /> : q.error ? <ErrorState error={q.error} /> : rows.length === 0 ? <EmptyState title="No requirements match these filters" /> : (
        <div className="overflow-x-auto"><table className="w-full min-w-[820px] text-sm">
          <thead><tr className="border-b border-paper-100 text-left text-xs text-charcoal-500"><th className="px-4 py-2">Buyer community</th><th className="px-4 py-2">Needed</th><th className="px-4 py-2">Max price</th><th className="px-4 py-2">Window (IST)</th><th className="px-4 py-2">Status</th><th className="px-4 py-2 text-right">Actions</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id} className={cn('border-b border-paper-100 last:border-0', r.is_mine && 'bg-lime-300/10')}>
              <td className="px-4 py-3"><div className="font-medium">{r.community_name}</div><div className="text-xs text-charcoal-500">{titleCase(r.community_type)} · {r.city} · {r.grid_zone}</div>
                <div className="mt-1 flex gap-1">{r.renewable_only && <Badge tone="green">Renewable only</Badge>}{r.is_demo && <Badge tone="amber">Demo</Badge>}{r.is_mine && <Badge tone="lime">Yours</Badge>}</div></td>
              <td className="num px-4 py-3"><div className="font-semibold">{fmtKwh(r.remaining_kwh)}</div><div className="text-xs text-charcoal-400">of {fmtKwh(r.energy_kwh)}</div></td>
              <td className="num px-4 py-3 font-semibold">{fmtNum(r.max_price_per_kwh, 2)}</td>
              <td className="px-4 py-3 text-xs">{fmtDateTime(r.window_start)}<br />→ {fmtDateTime(r.window_end)}</td>
              <td className="px-4 py-3"><StatusBadge status={r.status} /></td>
              <td className="px-4 py-3 text-right"><div className="flex justify-end gap-1.5">
                <Button size="sm" variant={r.is_mine ? 'primary' : 'ghost'} onClick={() => setMatchFor(r)}><Sparkles className="h-3.5 w-3.5" />Find matches</Button>
                {r.is_mine && ['open', 'draft'].includes(r.status) && <Button size="sm" variant="secondary" onClick={() => upd.mutate({ id: r.id, status: 'cancelled' })}>Cancel</Button>}
              </div></td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
      {matchFor && <MatchesModal title={`Offers matching ${matchFor.community_name}'s requirement`} query={{ requirement_id: matchFor.id }} onClose={() => setMatchFor(null)} onPropose={canTrade ? onProposeMatch : undefined} />}
    </Card>
  )
}

function MatchesTab({ onPropose }: { onPropose: (m: Match) => void }) {
  const { communityId, community, canTrade } = useSession()
  const q = useQuery({ queryKey: ['market', 'matches', communityId], queryFn: () => api<MatchesRes>('/marketplace/matches', { query: { community_id: communityId } }), enabled: !!communityId })
  if (q.isLoading) return <LoadingBlock />
  if (q.error) return <ErrorState error={q.error} />
  const d = q.data!
  return (
    <div className="space-y-4">
      <Card className="p-4">
        <div className="flex flex-wrap items-start gap-4">
          <div className="flex-1 text-sm"><div className="font-semibold">How matching works</div><p className="mt-1 text-xs text-charcoal-600">{d.method} Engine <code>{d.engine}</code>. Hard constraints (no time overlap, price &gt;5% over budget, distance limit, grid-zone restriction, renewable-only) make a pair ineligible.</p></div>
          <div className="flex flex-wrap gap-1.5">{Object.entries(d.weights).map(([k, v]) => <Badge key={k} tone="neutral">{k} {(v * 100).toFixed(0)}%</Badge>)}</div>
        </div>
      </Card>
      {d.matches.length === 0 ? <Card><EmptyState title={`No eligible matches for ${community?.community_name}`} body="Publish an offer (if you have surplus) or a requirement (if you need energy) so the engine can pair you with other communities." /></Card>
        : d.matches.map((m) => <MatchCard key={`${m.offer_id}-${m.requirement_id}`} m={m} perspective={communityId} onPropose={canTrade ? onPropose : undefined} />)}
    </div>
  )
}

function ProposalsTab() {
  const { communityId } = useSession()
  const qc = useQueryClient()
  const [status, setStatus] = useState('')
  const q = useQuery({ queryKey: ['market', 'proposals', communityId, status], queryFn: () => api<Proposal[]>('/proposals', { query: { community_id: communityId, status } }) })
  const act = useMutation({ mutationFn: (v: { id: number; action: string }) => api<Proposal>(`/proposals/${v.id}/${v.action}`, { method: 'POST' }),
    onSuccess: (p) => { toast.success(p.status === 'accepted' ? `Accepted — trade ${p.trade_reference} created` : `Proposal ${p.status}`); qc.invalidateQueries() }, onError: (e: Error) => toast.error(e.message) })
  return (
    <Card>
      <div className="flex items-center gap-2 border-b border-paper-100 px-4 py-3">
        <select aria-label="Proposal status" className="input w-40" value={status} onChange={(e) => setStatus(e.target.value)}>{['', 'proposed', 'accepted', 'rejected', 'cancelled'].map((s) => <option key={s} value={s}>{s ? titleCase(s) : 'All statuses'}</option>)}</select>
      </div>
      {q.isLoading ? <LoadingBlock /> : q.error ? <ErrorState error={q.error} /> : !q.data?.length ? <EmptyState title="No proposals yet" body="Create one from an offer or a match." /> : (
        <ul className="divide-y divide-paper-100">{q.data.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center gap-4 px-4 py-3">
            <div className="min-w-[240px] flex-1">
              <Link to={`/marketplace/proposals/${p.id}`} className="font-medium hover:underline">#{p.id} · {p.seller_name} → {p.buyer_name}</Link>
              <div className="text-xs text-charcoal-500">{fmtKwh(p.energy_kwh, 1)} at {fmtNum(p.price_per_kwh, 2)}/kWh = {fmtMoney(p.total_value)} · {fmtDateTime(p.delivery_start)}</div>
              <div className="mt-1 flex gap-1.5 text-[11px]"><span>Seller: <b>{p.seller_decision ?? 'pending'}</b></span><span>· Buyer: <b>{p.buyer_decision ?? 'pending'}</b></span>{p.match_score !== null && <span>· score {p.match_score.toFixed(0)}</span>}</div>
            </div>
            <StatusBadge status={p.status} />
            <div className="flex gap-1.5">
              {p.pending_my_decision && <><Button size="sm" onClick={() => act.mutate({ id: p.id, action: 'accept' })}>Accept</Button><Button size="sm" variant="secondary" onClick={() => act.mutate({ id: p.id, action: 'reject' })}>Reject</Button></>}
              {p.status === 'proposed' && !p.pending_my_decision && <Button size="sm" variant="ghost" onClick={() => act.mutate({ id: p.id, action: 'cancel' })}>Withdraw</Button>}
              {p.trade_id && <Link to={`/marketplace/trades/${p.trade_id}`}><Button size="sm" variant="secondary">View trade</Button></Link>}
            </div>
          </li>
        ))}</ul>
      )}
    </Card>
  )
}

function TradesTab() {
  const { communityId } = useSession()
  const [status, setStatus] = useState('')
  const q = useQuery({ queryKey: ['market', 'trades', communityId, status], queryFn: () => api<Trade[]>('/trades', { query: { community_id: communityId, status } }) })
  return (
    <Card>
      <div className="flex items-center gap-2 border-b border-paper-100 px-4 py-3">
        <select aria-label="Trade status" className="input w-48" value={status} onChange={(e) => setStatus(e.target.value)}>{['', 'accepted', 'awaiting_verification', 'verified', 'settlement_pending', 'settled', 'cancelled', 'failed'].map((s) => <option key={s} value={s}>{s ? titleCase(s) : 'All statuses'}</option>)}</select>
      </div>
      {q.isLoading ? <LoadingBlock /> : q.error ? <ErrorState error={q.error} /> : !q.data?.length ? <EmptyState title="No trades yet" /> : (
        <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-sm">
          <thead><tr className="border-b border-paper-100 text-left text-xs text-charcoal-500"><th className="px-4 py-2">Reference</th><th className="px-4 py-2">Parties</th><th className="px-4 py-2">Energy</th><th className="px-4 py-2">Value</th><th className="px-4 py-2">Delivery</th><th className="px-4 py-2">Status</th></tr></thead>
          <tbody>{q.data.map((t) => (
            <tr key={t.id} className="border-b border-paper-100 last:border-0 hover:bg-paper-50">
              <td className="px-4 py-3"><Link to={`/marketplace/trades/${t.id}`} className="font-mono text-xs font-medium text-emerald-700 hover:underline">{t.reference}</Link></td>
              <td className="px-4 py-3"><span className={cn(t.seller_community_id === communityId && 'font-semibold')}>{t.seller_name}</span> → <span className={cn(t.buyer_community_id === communityId && 'font-semibold')}>{t.buyer_name}</span></td>
              <td className="num px-4 py-3">{fmtKwh(t.energy_kwh, 1)}</td><td className="num px-4 py-3">{fmtMoney(t.total_value, t.currency)}</td>
              <td className="px-4 py-3 text-xs">{fmtDateTime(t.delivery_start)}</td>
              <td className="px-4 py-3"><div className="flex flex-wrap gap-1"><StatusBadge status={t.status} />{t.is_simulated && <Badge tone="amber">Simulated</Badge>}</div></td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
    </Card>
  )
}

export function MarketplacePage() {
  const { communityId, canTrade, me } = useSession()
  const [params, setParams] = useSearchParams()
  const tab = (params.get('tab') as Tab) || 'offers'
  const [offerOpen, setOfferOpen] = useState(false)
  const [reqOpen, setReqOpen] = useState(false)
  const [proposal, setProposal] = useState<{ offer?: Offer; match?: Match } | null>(null)
  const s = useQuery({ queryKey: ['market', 'summary'], queryFn: () => api<Summary>('/marketplace/summary') })
  if (!me?.memberships.length) return <NeedCommunity />
  const settled = s.data?.trades_by_status.settled
  return (
    <div className="space-y-6">
      <PageHeader title="Energy Marketplace" subtitle="Communities publish surplus and requirements; the matching engine pairs compatible communities with transparent scores. Agreements are recorded; physical delivery, metering and settlement depend on your utility and authorised partners."
        actions={<>
          <Button variant="lime" disabled={!canTrade || !communityId} title={canTrade ? '' : 'Requires energy manager role'} onClick={() => setOfferOpen(true)}><ArrowUpFromLine className="h-4 w-4" />Publish surplus</Button>
          <Button disabled={!canTrade || !communityId} title={canTrade ? '' : 'Requires energy manager role'} onClick={() => setReqOpen(true)}><ArrowDownToLine className="h-4 w-4" />Publish requirement</Button>
        </>} />
      <div className="grid gap-4 lg:grid-cols-[1fr_1.3fr]">
        <div className="grid grid-cols-2 gap-4">
          <Stat label="Open supply" value={fmtKwh(s.data?.open_supply_kwh)} sub={`${s.data?.open_offers ?? 0} offers · avg ask ${fmtNum(s.data?.avg_ask, 2)}`} />
          <Stat label="Open demand" value={fmtKwh(s.data?.open_demand_kwh)} sub={`${s.data?.open_requirements ?? 0} requirements · avg max ${fmtNum(s.data?.avg_bid_max, 2)}`} />
          <Stat accent label="Settled trades" value={fmtNum(settled?.count ?? 0)} sub={`${fmtKwh(settled?.kwh ?? 0)} · simulated settlement`} />
          <Stat label="Active trades" value={fmtNum(['accepted', 'awaiting_verification', 'verified', 'settlement_pending'].reduce((a, k) => a + (s.data?.trades_by_status[k]?.count ?? 0), 0))} sub="in lifecycle" />
        </div>
        <Card>
          <CardHeader title="Trading volume" subtitle="Agreed energy by delivery day (excludes cancelled/failed)" />
          <div className="h-44 p-3">{s.data?.volume_by_day.length ? (
            <ResponsiveContainer><BarChart data={s.data.volume_by_day}><CartesianGrid {...gridProps} /><XAxis dataKey="day" {...axisProps} tickFormatter={(v) => axisLabel(v, 'daily')} /><YAxis {...axisProps} width={44} />
              <Tooltip {...tooltipStyle} labelFormatter={(v) => axisLabel(String(v), 'daily')} formatter={(v: number, n) => n === 'kwh' ? fmtKwh(v) : v} /><Bar dataKey="kwh" name="kwh" fill="#047857" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer>
          ) : <EmptyState title="No trades yet" />}</div>
        </Card>
      </div>
      <Tabs value={tab} onChange={(v) => setParams({ tab: v })} items={[
        { value: 'offers', label: 'Surplus offers', count: s.data?.open_offers }, { value: 'requirements', label: 'Requirements', count: s.data?.open_requirements },
        { value: 'matches', label: <span className="inline-flex items-center gap-1"><Sparkles className="h-3.5 w-3.5" />AI matches</span> },
        { value: 'proposals', label: 'Proposals' }, { value: 'trades', label: 'Trades' },
      ]} />
      {tab === 'offers' && <OffersTab onPropose={(o) => setProposal({ offer: o })} />}
      {tab === 'requirements' && <RequirementsTab onProposeMatch={(m) => setProposal({ match: m })} />}
      {tab === 'matches' && <MatchesTab onPropose={(m) => setProposal({ match: m })} />}
      {tab === 'proposals' && <ProposalsTab />}
      {tab === 'trades' && <TradesTab />}
      <OfferModal open={offerOpen} onClose={() => setOfferOpen(false)} />
      <RequirementModal open={reqOpen} onClose={() => setReqOpen(false)} />
      {proposal && <ProposalModal key={`${proposal.offer?.id}-${proposal.match?.offer_id}-${proposal.match?.requirement_id}`} open offer={proposal.offer} match={proposal.match} onClose={() => setProposal(null)} />}
    </div>
  )
}
