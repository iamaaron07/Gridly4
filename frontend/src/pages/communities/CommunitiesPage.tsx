import { useQuery } from '@tanstack/react-query'
import { BatteryCharging, Building2, GitCompare, Plus, Sun, Users } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '@/api/client'
import type { CommunityListItem } from '@/api/types'
import { Badge, Button, Card, EmptyState, ErrorState, LoadingBlock, PageHeader, Tabs } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { fmtKwh, fmtNum, titleCase } from '@/lib/format'
import { CompareView } from './CompareView'
import { CreateCommunityModal } from './CreateCommunity'

type Tab = 'mine' | 'all' | 'compare'

function CommunityCard({ c }: { c: CommunityListItem }) {
  const body = (
    <Card className="h-full p-5 transition-shadow hover:shadow-lg">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold text-forest-950">{c.name}</h3>
          <p className="text-xs text-charcoal-500">{c.code} · {c.city}{c.region ? `, ${c.region}` : ''}</p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <Badge tone="green">{titleCase(c.community_type)}</Badge>
          {c.is_demo && <Badge tone="amber">Demo</Badge>}
        </div>
      </div>
      <div className="mt-4 grid grid-cols-3 gap-2 text-xs">
        <div><Users className="mb-1 h-3.5 w-3.5 text-charcoal-400" /><div className="num font-semibold">{fmtNum(c.num_units)}</div><div className="text-charcoal-500">units</div></div>
        <div><Sun className="mb-1 h-3.5 w-3.5 text-emerald-600" /><div className="num font-semibold">{fmtNum(c.solar_capacity_kw)} kW</div><div className="text-charcoal-500">solar</div></div>
        <div><BatteryCharging className="mb-1 h-3.5 w-3.5 text-teal-600" /><div className="num font-semibold">{c.battery_capacity_kwh ? `${fmtNum(c.battery_capacity_kwh)} kWh` : '—'}</div><div className="text-charcoal-500">battery</div></div>
      </div>
      <div className="mt-4 flex flex-wrap gap-2 border-t border-paper-100 pt-3 text-xs">
        <span className="rounded-md bg-lime-300/30 px-2 py-0.5 text-forest-900">Offering {fmtKwh(c.open_offers_kwh)}</span>
        <span className="rounded-md bg-orange-50 px-2 py-0.5 text-orange-800">Needs {fmtKwh(c.open_requirements_kwh)}</span>
        {c.my_role && <span className="ml-auto text-charcoal-500">{titleCase(c.my_role)}</span>}
      </div>
    </Card>
  )
  return c.is_member ? <Link to={`/communities/${c.id}`} className="block h-full">{body}</Link> : body
}

export function CommunitiesPage() {
  const [params, setParams] = useSearchParams()
  const [tab, setTab] = useState<Tab>((params.get('tab') as Tab) || 'mine')
  const [creating, setCreating] = useState(params.get('create') === '1')
  const [search, setSearch] = useState('')
  const [type, setType] = useState('')
  const { me } = useSession()
  const scope = tab === 'all' ? 'all' : 'mine'
  const q = useQuery({ queryKey: ['communities', scope], queryFn: () => api<CommunityListItem[]>(`/communities?scope=${scope}`) })
  useEffect(() => { if (params.get('create') === '1') setCreating(true) }, [params])
  const rows = useMemo(() => (q.data ?? []).filter((c) =>
    (!search || `${c.name} ${c.city} ${c.code}`.toLowerCase().includes(search.toLowerCase())) && (!type || c.community_type === type)), [q.data, search, type])
  return (
    <div>
      <PageHeader title="Communities" subtitle="The community is Gridly4's unit of energy management and trading. Manage your communities, explore the directory and compare performance."
        actions={<Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" />Create community</Button>} />
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <Tabs value={tab} onChange={(v) => { setTab(v); setParams(v === 'mine' ? {} : { tab: v }) }} items={[
          { value: 'mine', label: 'My communities', count: me?.memberships.length },
          { value: 'all', label: 'Directory' },
          { value: 'compare', label: <span className="inline-flex items-center gap-1"><GitCompare className="h-3.5 w-3.5" />Compare</span> },
        ]} />
        {tab !== 'compare' && <>
          <input aria-label="Search communities" className="input w-56" placeholder="Search name, city, code…" value={search} onChange={(e) => setSearch(e.target.value)} />
          <select aria-label="Filter by type" className="input w-40" value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">All types</option>{['residential', 'campus', 'commercial', 'industrial', 'mixed'].map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}
          </select>
        </>}
      </div>
      {tab === 'compare' ? <CompareView /> : q.isLoading ? <LoadingBlock /> : q.error ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : rows.length === 0 ? (
        <Card><EmptyState icon={<Building2 className="h-6 w-6" />} title={tab === 'mine' ? 'No communities yet' : 'No communities match your filters'}
          action={tab === 'mine' ? <Button onClick={() => setCreating(true)}>Create community</Button> : undefined} /></Card>
      ) : (
        <>
          {tab === 'all' && <p className="mb-3 text-xs text-charcoal-500">Directory shows public profile information only. Detailed energy data is visible to members.</p>}
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{rows.map((c) => <CommunityCard key={c.id} c={c} />)}</div>
        </>
      )}
      <CreateCommunityModal open={creating} onClose={() => { setCreating(false); if (params.get('create')) setParams({}) }} />
    </div>
  )
}
