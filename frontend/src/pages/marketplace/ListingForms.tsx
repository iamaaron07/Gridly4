import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Calculator, Sparkles } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { toast } from 'sonner'
import { api } from '@/api/client'
import type { Match, Offer, Requirement } from '@/api/types'
import { Badge, Button, Field, Modal } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { fmtNum, localInputToIso } from '@/lib/format'
import { MatchCard } from './MatchCard'

/** Default window: tomorrow 10:00–15:00 IST (the solar window, where most surplus exists). */
function defaultWindow(startHour = 10, endHour = 15) {
  const istNow = new Date(Date.now() + 5.5 * 3600_000)
  const day = new Date(Date.UTC(istNow.getUTCFullYear(), istNow.getUTCMonth(), istNow.getUTCDate() + 1)).toISOString().slice(0, 10)
  const hh = (h: number) => String(h).padStart(2, '0')
  return { start: `${day}T${hh(startHour)}:00`, end: `${day}T${hh(endHour)}:00` }
}

interface PriceSuggestion { suggested_price_per_kwh: number; steps: { step: string; value: number; explanation: string }[]; formula: string; disclaimer: string; clamp: string | null }

function PriceHelper({ sellerId, start, end, onUse }: { sellerId: number; start: string; end: string; onUse: (p: number) => void }) {
  const m = useMutation({
    mutationFn: () => api<PriceSuggestion>('/pricing/suggest', { body: { seller_community_id: sellerId, window_start: localInputToIso(start), window_end: localInputToIso(end) } }),
    onError: (e: Error) => toast.error(e.message),
  })
  return (
    <div className="rounded-xl border border-paper-200 bg-paper-50 p-3 md:col-span-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-sm font-medium"><Calculator className="h-4 w-4 text-emerald-700" />Dynamic price suggestion</span>
        <Button type="button" size="sm" variant="secondary" loading={m.isPending} onClick={() => m.mutate()} disabled={!start || !end}>Calculate</Button>
      </div>
      {m.data && (
        <div className="mt-2 space-y-1 text-xs">
          <div className="flex items-center gap-2"><span className="num font-display text-xl font-semibold text-forest-950">{fmtNum(m.data.suggested_price_per_kwh, 2)}</span><span className="text-charcoal-500">per kWh</span>
            <Button type="button" size="sm" variant="lime" onClick={() => onUse(m.data!.suggested_price_per_kwh)}>Use this price</Button></div>
          <div className="font-mono text-[11px] text-forest-900">{m.data.formula}</div>
          {m.data.steps.map((s) => <div key={s.step} className="flex justify-between gap-3"><span className="text-charcoal-600">{s.explanation}</span><span className="num font-mono">{s.step === 'base' ? fmtNum(s.value, 2) : `× ${s.value}`}</span></div>)}
          {m.data.clamp && <div className="text-amber-800">{m.data.clamp}</div>}
          <div className="text-[11px] text-charcoal-400">{m.data.disclaimer}</div>
        </div>
      )}
    </div>
  )
}

export function OfferModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { communityId, community } = useSession()
  const qc = useQueryClient()
  const w = defaultWindow()
  const [f, setF] = useState({ energy: '200', price: '6.00', minp: '', start: w.start, end: w.end, renewable: true, notes: '', draft: false })
  const [err, setErr] = useState<Record<string, string>>({})
  const m = useMutation({
    mutationFn: () => api<Offer>('/marketplace/offers', { body: {
      community_id: communityId, energy_kwh: Number(f.energy), price_per_kwh: Number(f.price), min_price_per_kwh: f.minp ? Number(f.minp) : null,
      window_start: localInputToIso(f.start), window_end: localInputToIso(f.end), renewable: f.renewable, notes: f.notes, status: f.draft ? 'draft' : 'open' } }),
    onSuccess: () => { toast.success(f.draft ? 'Offer saved as draft' : 'Offer published to the marketplace'); qc.invalidateQueries({ queryKey: ['market'] }); onClose() },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const er: Record<string, string> = {}
    if (!(Number(f.energy) > 0)) er.energy = 'Enter a positive quantity'
    if (!(Number(f.price) > 0)) er.price = 'Enter a positive price'
    if (f.minp && Number(f.minp) > Number(f.price)) er.minp = 'Minimum cannot exceed the asking price'
    if (!f.start || !f.end || f.end <= f.start) er.end = 'End must be after start'
    else if (new Date(localInputToIso(f.end)) <= new Date()) er.end = 'Window must end in the future'
    setErr(er)
    if (!Object.keys(er).length) m.mutate()
  }
  return (
    <Modal open={open} onClose={onClose} title={`Publish surplus · ${community?.community_name ?? ''}`} wide>
      <form onSubmit={submit} noValidate className="grid gap-4 md:grid-cols-2">
        <Field label="Available energy (kWh)" htmlFor="o-e" error={err.energy}><input id="o-e" className="input" inputMode="decimal" value={f.energy} onChange={(e) => setF({ ...f, energy: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Asking price /kWh" htmlFor="o-p" error={err.price}><input id="o-p" className="input" inputMode="decimal" value={f.price} onChange={(e) => setF({ ...f, price: e.target.value })} /></Field>
          <Field label="Minimum /kWh" htmlFor="o-m" error={err.minp} hint="Optional floor"><input id="o-m" className="input" inputMode="decimal" value={f.minp} onChange={(e) => setF({ ...f, minp: e.target.value })} /></Field>
        </div>
        <Field label="Available from (IST)" htmlFor="o-s"><input id="o-s" type="datetime-local" className="input" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /></Field>
        <Field label="Available until (IST)" htmlFor="o-u" error={err.end}><input id="o-u" type="datetime-local" className="input" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} /></Field>
        {communityId && <PriceHelper sellerId={communityId} start={f.start} end={f.end} onUse={(p) => setF({ ...f, price: p.toFixed(2) })} />}
        <div className="md:col-span-2"><Field label="Notes" htmlFor="o-n"><input id="o-n" className="input" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field></div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-emerald-600" checked={f.renewable} onChange={(e) => setF({ ...f, renewable: e.target.checked })} />Renewable (solar) energy</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-emerald-600" checked={f.draft} onChange={(e) => setF({ ...f, draft: e.target.checked })} />Save as draft (not visible to others)</label>
        <div className="flex justify-end gap-2 md:col-span-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={m.isPending}>{f.draft ? 'Save draft' : 'Publish offer'}</Button></div>
      </form>
    </Modal>
  )
}

export function RequirementModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { communityId, community } = useSession()
  const qc = useQueryClient()
  const w = defaultWindow()
  const [f, setF] = useState({ energy: '250', maxp: '7.00', start: w.start, end: w.end, renewable: false, notes: '' })
  const [err, setErr] = useState<Record<string, string>>({})
  const [matches, setMatches] = useState<Match[] | null>(null)
  const m = useMutation({
    mutationFn: () => api<Requirement & { matches: Match[] }>('/marketplace/requirements', { body: {
      community_id: communityId, energy_kwh: Number(f.energy), max_price_per_kwh: Number(f.maxp), window_start: localInputToIso(f.start),
      window_end: localInputToIso(f.end), renewable_only: f.renewable, notes: f.notes } }),
    onSuccess: (r) => { toast.success('Requirement published'); qc.invalidateQueries({ queryKey: ['market'] }); setMatches(r.matches) },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const er: Record<string, string> = {}
    if (!(Number(f.energy) > 0)) er.energy = 'Enter a positive quantity'
    if (!(Number(f.maxp) > 0)) er.maxp = 'Enter a positive price'
    if (!f.start || !f.end || f.end <= f.start) er.end = 'End must be after start'
    else if (new Date(localInputToIso(f.end)) <= new Date()) er.end = 'Window must end in the future'
    setErr(er)
    if (!Object.keys(er).length) m.mutate()
  }
  const close = () => { setMatches(null); onClose() }
  return (
    <Modal open={open} onClose={close} title={`Publish energy requirement · ${community?.community_name ?? ''}`} wide>
      {matches ? (
        <div className="space-y-3">
          <div className="flex items-center gap-2 text-sm font-medium"><Sparkles className="h-4 w-4 text-emerald-600" />Matching engine found {matches.length} compatible offer(s)</div>
          {matches.length === 0 && <p className="text-sm text-charcoal-500">No eligible offers yet. Your requirement stays open and will appear in other communities' matches.</p>}
          {matches.map((x) => <MatchCard key={x.offer_id} m={x} perspective={communityId} />)}
          <div className="flex justify-end"><Button onClick={close}>Done — review in Matches tab</Button></div>
        </div>
      ) : (
        <form onSubmit={submit} noValidate className="grid gap-4 md:grid-cols-2">
          <Field label="Energy required (kWh)" htmlFor="r-e" error={err.energy}><input id="r-e" className="input" inputMode="decimal" value={f.energy} onChange={(e) => setF({ ...f, energy: e.target.value })} /></Field>
          <Field label="Maximum price /kWh" htmlFor="r-p" error={err.maxp} hint={community ? 'Compare with your grid retail tariff' : undefined}><input id="r-p" className="input" inputMode="decimal" value={f.maxp} onChange={(e) => setF({ ...f, maxp: e.target.value })} /></Field>
          <Field label="Needed from (IST)" htmlFor="r-s"><input id="r-s" type="datetime-local" className="input" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /></Field>
          <Field label="Needed until (IST)" htmlFor="r-u" error={err.end}><input id="r-u" type="datetime-local" className="input" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} /></Field>
          <div className="md:col-span-2"><Field label="Notes" htmlFor="r-n"><input id="r-n" className="input" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field></div>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-emerald-600" checked={f.renewable} onChange={(e) => setF({ ...f, renewable: e.target.checked })} />Renewable supply only</label>
          <div className="flex justify-end gap-2 md:col-span-2"><Button type="button" variant="secondary" onClick={close}>Cancel</Button><Button type="submit" loading={m.isPending}>Publish & find matches</Button></div>
        </form>
      )}
    </Modal>
  )
}

export function ProposalModal({ open, onClose, offer, match }: { open: boolean; onClose: () => void; offer?: Offer | null; match?: Match | null }) {
  const { communityId, community } = useSession()
  const qc = useQueryClient()
  const kwh = match?.matched_kwh ?? offer?.remaining_kwh ?? 0
  const price = match?.proposed_price_per_kwh ?? offer?.price_per_kwh ?? 0
  const [f, setF] = useState({ energy: String(kwh), price: String(price), message: '' })
  const [err, setErr] = useState('')
  const max = offer?.remaining_kwh ?? match?.matched_kwh ?? 0
  const m = useMutation({
    mutationFn: () => api('/proposals', { body: {
      offer_id: match?.offer_id ?? offer?.id, requirement_id: match?.requirement_id ?? null,
      buyer_community_id: match ? null : communityId, energy_kwh: Number(f.energy), price_per_kwh: Number(f.price), message: f.message } }),
    onSuccess: () => { toast.success('Proposal sent. The other community must accept it.'); qc.invalidateQueries({ queryKey: ['market'] }); onClose() },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!(Number(f.energy) > 0) || Number(f.energy) > max + 1e-9) return setErr(`Enter between 0 and ${fmtNum(max, 1)} kWh`)
    if (!(Number(f.price) > 0)) return setErr('Enter a positive price')
    setErr(''); m.mutate()
  }
  const counter = match ? (match.buyer_id === communityId ? match.seller_name : match.buyer_name) : offer?.community_name
  return (
    <Modal open={open} onClose={onClose} title="Create trade proposal">
      <form onSubmit={submit} noValidate className="space-y-4">
        <p className="text-sm text-charcoal-600">Proposing on behalf of <b>{community?.community_name}</b> to <b>{counter}</b>. Proposing counts as your community's acceptance; the trade is agreed when the other side accepts.</p>
        {match && <Badge tone="green">Match score {match.score.toFixed(0)}/100</Badge>}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Energy (kWh)" htmlFor="p-e" hint={`Max ${fmtNum(max, 1)}`}><input id="p-e" className="input" value={f.energy} onChange={(e) => setF({ ...f, energy: e.target.value })} /></Field>
          <Field label="Price /kWh" htmlFor="p-p"><input id="p-p" className="input" value={f.price} onChange={(e) => setF({ ...f, price: e.target.value })} /></Field>
        </div>
        <Field label="Message (optional)" htmlFor="p-m"><input id="p-m" className="input" value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })} /></Field>
        {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
        <p className="text-xs text-charcoal-500">Total: <b className="num">{fmtNum(Number(f.energy) * Number(f.price), 2)}</b>. Gridly4 records the commercial agreement; physical delivery depends on your utility and authorised partners.</p>
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={m.isPending}>Send proposal</Button></div>
      </form>
    </Modal>
  )
}
