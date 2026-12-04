import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Kpi, Match } from '@/api/types'
import { DataSourceBadge, KpiCard, StatusBadge } from '@/components/ui/domain'
import { MatchCard } from '@/pages/marketplace/MatchCard'

describe('DataSourceBadge', () => {
  it('always calls out simulated data', () => {
    render(<DataSourceBadge sources={['simulated']} />)
    expect(screen.getByText('Simulated data')).toBeInTheDocument()
  })
  it('flags partly simulated data', () => {
    render(<DataSourceBadge sources={['csv_import', 'simulated']} />)
    expect(screen.getByText('Partly simulated')).toBeInTheDocument()
  })
  it('labels imported data', () => {
    render(<DataSourceBadge sources={['csv_import']} />)
    expect(screen.getByText('Imported data')).toBeInTheDocument()
  })
})

describe('StatusBadge', () => {
  it('renders human labels', () => {
    render(<StatusBadge status="configured_not_connected" />)
    expect(screen.getByText('Configured · not connected')).toBeInTheDocument()
  })
})

describe('KpiCard', () => {
  const kpi: Kpi = { key: 'savings', label: 'Estimated savings vs baseline', value: 1234.5, formula: 'baseline cost − net energy cost',
    inputs: { consumption_kwh: 100 }, nature: 'simulated', unit: 'INR' }
  it('reveals its formula and inputs on demand', async () => {
    render(<KpiCard kpi={kpi} currency="INR" />)
    expect(screen.getByText('Simulated')).toBeInTheDocument()
    expect(screen.queryByText('baseline cost − net energy cost')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /how is this calculated/i }))
    expect(screen.getByText('baseline cost − net energy cost')).toBeInTheDocument()
    expect(screen.getByText('Consumption Kwh')).toBeInTheDocument()
  })
})

const match: Match = {
  offer_id: 1, requirement_id: 2, seller_id: 10, seller_name: 'Seller Society', buyer_id: 20, buyer_name: 'Buyer Park', eligible: true,
  score: 87.5, matched_kwh: 200, proposed_price_per_kwh: 6, overlap_start: '2026-12-03T05:30:00+00:00', overlap_end: '2026-12-03T09:30:00+00:00',
  overlap_hours: 4, distance_km: 12, buyer_benefit: 900, seller_benefit: 600, summary: 'Seller Society → Buyer Park: score 88/100.',
  limitations: ['Seller reliability is unproven (no verified trades).'], engine: 'weighted-rules@1.0.0',
  factors: [{ factor: 'time', weight: 0.25, score: 1, contribution: 25, explanation: '4.0 h overlap covers 100%' }],
}

describe('MatchCard', () => {
  it('shows score, perspective, limitations and the factor explanation', async () => {
    const proposed: Match[] = []
    render(<MatchCard m={match} perspective={20} onPropose={(m) => proposed.push(m)} />)
    expect(screen.getByRole('img', { name: /match score 88 out of 100/i })).toBeInTheDocument()
    expect(screen.getByText('You buy')).toBeInTheDocument()
    expect(screen.getByText(/reliability is unproven/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /why this match/i }))
    expect(screen.getByText('4.0 h overlap covers 100%')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /create trade proposal/i }))
    expect(proposed).toHaveLength(1)
  })
  it('hides the propose action for ineligible matches', () => {
    render(<MatchCard m={{ ...match, eligible: false, score: 0 }} perspective={20} onPropose={() => undefined} />)
    expect(screen.getByText('Not eligible')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /create trade proposal/i })).not.toBeInTheDocument()
  })
})
