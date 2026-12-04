import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'
import { toast } from 'sonner'
import { api } from '@/api/client'
import type { Community } from '@/api/types'
import { NeedCommunity } from '@/components/NeedCommunity'
import { InfoNote } from '@/components/ui/domain'
import { Badge, Button, Card, CardHeader, Field, LoadingBlock, PageHeader } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { fmtDate, titleCase } from '@/lib/format'
import { SettingsForm } from './communities/SettingsForm'

interface PricingCfg { name: string; peak_hours: number[]; offpeak_hours: number[]; peak_multiplier: number; offpeak_multiplier: number; solar_hours_multiplier: number; supply_demand_sensitivity: number; battery_adjustment: number; floor_price_per_kwh: number; cap_price_per_kwh: number; is_platform_default: boolean }

const hoursToStr = (h: number[]) => h.join(', ')
const strToHours = (s: string) => s.split(',').map((x) => x.trim()).filter(Boolean).map(Number)

function PricingConfigCard({ communityId, editable }: { communityId: number; editable: boolean }) {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['pricing-config', communityId], queryFn: () => api<PricingCfg>(`/pricing/config/${communityId}`) })
  const [f, setF] = useState<Record<string, string>>({})
  useEffect(() => {
    if (q.data) setF({ peak_hours: hoursToStr(q.data.peak_hours), offpeak_hours: hoursToStr(q.data.offpeak_hours), peak_multiplier: String(q.data.peak_multiplier), offpeak_multiplier: String(q.data.offpeak_multiplier),
      solar_hours_multiplier: String(q.data.solar_hours_multiplier), supply_demand_sensitivity: String(q.data.supply_demand_sensitivity), battery_adjustment: String(q.data.battery_adjustment),
      floor_price_per_kwh: String(q.data.floor_price_per_kwh), cap_price_per_kwh: String(q.data.cap_price_per_kwh) })
  }, [q.data])
  const m = useMutation({
    mutationFn: () => api(`/pricing/config/${communityId}`, { method: 'PUT', body: { name: 'Community pricing', peak_hours: strToHours(f.peak_hours), offpeak_hours: strToHours(f.offpeak_hours),
      ...Object.fromEntries(['peak_multiplier', 'offpeak_multiplier', 'solar_hours_multiplier', 'supply_demand_sensitivity', 'battery_adjustment', 'floor_price_per_kwh', 'cap_price_per_kwh'].map((k) => [k, Number(f[k])])) } }),
    onSuccess: () => { toast.success('Pricing configuration saved'); qc.invalidateQueries({ queryKey: ['pricing-config'] }) },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const hours = [...strToHours(f.peak_hours), ...strToHours(f.offpeak_hours)]
    if (hours.some((h) => Number.isNaN(h) || h < 0 || h > 23)) return toast.error('Hours must be integers 0–23, comma-separated')
    if (Number(f.cap_price_per_kwh) <= Number(f.floor_price_per_kwh)) return toast.error('Cap must exceed floor')
    m.mutate()
  }
  if (q.isLoading || !f.peak_hours) return <Card><LoadingBlock /></Card>
  const fld = (k: string, label: string) => <Field label={label} htmlFor={`p-${k}`}><input id={`p-${k}`} className="input" disabled={!editable} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></Field>
  return (
    <Card>
      <CardHeader title="Dynamic pricing parameters" subtitle={q.data?.is_platform_default ? 'Currently using the platform default; saving creates a community-specific configuration.' : 'Community-specific configuration'} />
      <form onSubmit={submit} className="grid gap-4 p-5 md:grid-cols-3" noValidate>
        {fld('peak_hours', 'Peak hours (IST)')}{fld('offpeak_hours', 'Off-peak hours (IST)')}{fld('peak_multiplier', 'Peak multiplier')}
        {fld('offpeak_multiplier', 'Off-peak multiplier')}{fld('solar_hours_multiplier', 'Solar-hours multiplier (10–15h)')}{fld('supply_demand_sensitivity', 'Supply/demand sensitivity (0–1)')}
        {fld('battery_adjustment', 'Battery discount (0–0.5)')}{fld('floor_price_per_kwh', 'Floor price /kWh')}{fld('cap_price_per_kwh', 'Cap price /kWh')}
        <div className="md:col-span-3"><InfoNote>price = midpoint(export, retail tariff) × time-of-day × supply/demand × battery, clamped to [floor, cap]. Suggested prices are reference values, not regulated tariffs.</InfoNote></div>
        <div className="flex justify-end md:col-span-3"><Button type="submit" disabled={!editable} loading={m.isPending}>Save pricing</Button></div>
      </form>
    </Card>
  )
}

export function SettingsPage() {
  const { me, communityId, community } = useSession()
  const q = useQuery({ queryKey: ['community', communityId], queryFn: () => api<Community>(`/communities/${communityId}`), enabled: !!communityId })
  const isAdmin = community?.role === 'community_admin' || !!me?.is_platform_admin
  return (
    <div className="space-y-6">
      <PageHeader title="Settings" subtitle="Your profile and the selected community's configuration." />
      <Card>
        <CardHeader title="Profile" />
        <dl className="grid gap-4 p-5 text-sm sm:grid-cols-3">
          <div><dt className="label">Name</dt><dd>{me?.full_name}</dd></div>
          <div><dt className="label">Email</dt><dd>{me?.email}</dd></div>
          <div><dt className="label">Member since</dt><dd>{fmtDate(me?.created_at)}</dd></div>
          <div className="sm:col-span-3"><dt className="label mb-1">Memberships</dt><dd className="flex flex-wrap gap-2">{me?.memberships.map((m) => <Badge key={m.community_id} tone="neutral">{m.community_name} · {titleCase(m.role)}</Badge>)}{me?.is_platform_admin && <Badge tone="dark">Platform administrator</Badge>}</dd></div>
        </dl>
      </Card>
      {!communityId ? <NeedCommunity /> : q.isLoading ? <LoadingBlock /> : q.data && <>
        <SettingsForm key={q.data.id} community={q.data} editable={isAdmin} />
        <PricingConfigCard communityId={communityId} editable={isAdmin} />
      </>}
    </div>
  )
}
