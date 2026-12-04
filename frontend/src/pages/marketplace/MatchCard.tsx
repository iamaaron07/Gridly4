import { AlertCircle, ArrowRight, Clock, MapPin } from 'lucide-react'
import { useState } from 'react'
import type { Match } from '@/api/types'
import { Badge, Button, Card } from '@/components/ui/primitives'
import { cn, fmtDateTime, fmtKwh, fmtMoney, titleCase } from '@/lib/format'

export function ScoreRing({ score, size = 56 }: { score: number; size?: number }) {
  const r = size / 2 - 5
  const circ = 2 * Math.PI * r
  const color = score >= 80 ? '#10b981' : score >= 60 ? '#a3d12e' : score > 0 ? '#e0a33a' : '#a8b0ac'
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} role="img" aria-label={`Match score ${score.toFixed(0)} out of 100`}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} stroke="#eceae2" strokeWidth="5" fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth="5" fill="none" strokeLinecap="round" strokeDasharray={`${(score / 100) * circ} ${circ}`} />
      </svg>
      <span className="num absolute inset-0 flex items-center justify-center font-display text-sm font-semibold text-forest-950">{score.toFixed(0)}</span>
    </div>
  )
}

export function FactorBars({ m }: { m: Match }) {
  return (
    <div className="space-y-2">
      {m.factors.map((f) => (
        <div key={f.factor}>
          <div className="flex items-baseline justify-between gap-2 text-xs">
            <span className="font-medium capitalize text-charcoal-700">{f.factor} <span className="text-charcoal-400">· weight {(f.weight * 100).toFixed(0)}%</span></span>
            <span className="num font-mono text-charcoal-600">{f.contribution.toFixed(1)} / {(f.weight * 100).toFixed(0)}</span>
          </div>
          <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-paper-100"><div className="h-full rounded-full bg-emerald-500" style={{ width: `${f.score * 100}%` }} /></div>
          <p className="mt-0.5 text-[11px] text-charcoal-500">{f.explanation}</p>
        </div>
      ))}
    </div>
  )
}

export function MatchCard({ m, perspective, currency = 'INR', onPropose }: { m: Match; perspective?: number | null; currency?: string; onPropose?: (m: Match) => void }) {
  const [open, setOpen] = useState(false)
  const buying = perspective === m.buyer_id
  const selling = perspective === m.seller_id
  return (
    <Card data-testid="match-card" className={cn('p-4', !m.eligible && 'opacity-70')}>
      <div className="flex items-start gap-4">
        <ScoreRing score={m.score} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 text-sm font-semibold text-forest-950">
            <span>{m.seller_name}</span><ArrowRight className="h-3.5 w-3.5 text-charcoal-400" /><span>{m.buyer_name}</span>
            {!m.eligible && <Badge tone="red">Not eligible</Badge>}
            {buying && <Badge tone="blue">You buy</Badge>}{selling && <Badge tone="lime">You sell</Badge>}
          </div>
          <p className="mt-1 text-xs text-charcoal-600">{m.summary}</p>
          <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-xs sm:grid-cols-4">
            <div><div className="label">Energy</div><div className="num font-semibold">{fmtKwh(m.matched_kwh, 1)}</div></div>
            <div><div className="label">Price</div><div className="num font-semibold">{fmtMoney(m.proposed_price_per_kwh, currency, 2)}/kWh</div></div>
            <div><div className="label">Buyer saving</div><div className={cn('num font-semibold', m.buyer_benefit < 0 && 'text-red-600')}>{fmtMoney(m.buyer_benefit, currency)}</div></div>
            <div><div className="label">Seller gain vs export</div><div className="num font-semibold">{fmtMoney(m.seller_benefit, currency)}</div></div>
          </div>
          <div className="mt-2 flex flex-wrap gap-3 text-[11px] text-charcoal-500">
            <span className="inline-flex items-center gap-1"><Clock className="h-3 w-3" />{m.overlap_start ? `${fmtDateTime(m.overlap_start)} – ${fmtDateTime(m.overlap_end)} (${m.overlap_hours} h)` : 'No overlap'}</span>
            {m.distance_km !== null && <span className="inline-flex items-center gap-1"><MapPin className="h-3 w-3" />{m.distance_km} km</span>}
          </div>
          {m.limitations.length > 0 && (
            <ul className="mt-2 space-y-0.5">
              {m.limitations.map((l) => <li key={l} className="flex items-start gap-1 text-[11px] text-amber-800"><AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />{l}</li>)}
            </ul>
          )}
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Button size="sm" variant="ghost" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? 'Hide' : 'Why this match?'} </Button>
            {onPropose && m.eligible && <Button size="sm" onClick={() => onPropose(m)}>Create trade proposal</Button>}
            <span className="ml-auto text-[10px] text-charcoal-400">{titleCase(m.engine.split('@')[0])} engine · rule-based</span>
          </div>
          {open && <div className="mt-3 rounded-xl border border-paper-100 bg-paper-50 p-3"><FactorBars m={m} /></div>}
        </div>
      </div>
    </Card>
  )
}
