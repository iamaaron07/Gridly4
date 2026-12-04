import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { toast } from 'sonner'
import { api } from '@/api/client'
import type { Community } from '@/api/types'
import { Button, Card, CardHeader, Field } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'

export function SettingsForm({ community: c, editable }: { community: Community; editable: boolean }) {
  const qc = useQueryClient()
  const { refresh } = useSession()
  const p = c.preferences as { max_distance_km?: number; same_grid_zone_only?: boolean; renewable_only?: boolean; min_price?: number }
  const [f, setF] = useState({
    name: c.name, description: c.description, grid_zone: c.grid_zone, num_units: String(c.num_units),
    solar_capacity_kw: String(c.solar_capacity_kw), retail: String(c.retail_tariff_per_kwh), export: String(c.export_tariff_per_kwh),
    ef: c.emission_factor_kg_per_kwh ? String(c.emission_factor_kg_per_kwh) : '', maxd: p.max_distance_km ? String(p.max_distance_km) : '',
    zoneOnly: !!p.same_grid_zone_only, renew: !!p.renewable_only, minp: p.min_price ? String(p.min_price) : '',
  })
  const [err, setErr] = useState<Record<string, string>>({})
  const m = useMutation({
    mutationFn: () => api<Community>(`/communities/${c.id}`, {
      method: 'PATCH', body: {
        name: f.name, description: f.description, grid_zone: f.grid_zone, num_units: Number(f.num_units),
        solar_capacity_kw: Number(f.solar_capacity_kw), retail_tariff_per_kwh: Number(f.retail), export_tariff_per_kwh: Number(f.export),
        emission_factor_kg_per_kwh: f.ef ? Number(f.ef) : null,
        preferences: { max_distance_km: f.maxd ? Number(f.maxd) : null, same_grid_zone_only: f.zoneOnly, renewable_only: f.renew, min_price: f.minp ? Number(f.minp) : null },
      },
    }),
    onSuccess: () => { toast.success('Settings saved'); qc.invalidateQueries(); refresh() },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const er: Record<string, string> = {}
    if (f.name.trim().length < 2) er.name = 'Required'
    if (!(Number(f.num_units) >= 1)) er.num_units = 'At least 1'
    if (!(Number(f.retail) > 0)) er.retail = 'Must be > 0'
    if (!(Number(f.export) >= 0)) er.export = 'Must be ≥ 0'
    if (f.ef && !(Number(f.ef) > 0 && Number(f.ef) <= 2)) er.ef = 'Between 0 and 2 kg/kWh'
    if (f.maxd && !(Number(f.maxd) > 0)) er.maxd = 'Must be > 0'
    setErr(er)
    if (!Object.keys(er).length) m.mutate()
  }
  const inp = (k: keyof typeof f, label: string, hint?: string) => (
    <Field label={label} htmlFor={`s-${k}`} error={err[k]} hint={hint}>
      <input id={`s-${k}`} className="input" disabled={!editable} value={String(f[k])} onChange={(e) => setF({ ...f, [k]: e.target.value })} />
    </Field>
  )
  return (
    <Card>
      <CardHeader title="Community settings" subtitle={editable ? 'Tariffs, emission factor and matching preferences' : 'Read-only: requires the community admin role'} />
      <form onSubmit={submit} className="grid gap-4 p-5 md:grid-cols-3" noValidate>
        {inp('name', 'Name')}{inp('grid_zone', 'Grid zone')}{inp('num_units', 'Units')}
        {inp('solar_capacity_kw', 'Solar capacity (kW)')}{inp('retail', `Retail tariff (${c.currency}/kWh)`, 'Used for baseline cost and buyer savings')}{inp('export', `Export tariff (${c.currency}/kWh)`)}
        {inp('ef', 'Emission factor (kg CO₂/kWh)', 'Leave blank to use the platform default')}{inp('maxd', 'Max trading distance (km)')}{inp('minp', 'Preferred minimum sale price')}
        <div className="md:col-span-3"><Field label="Description" htmlFor="s-desc"><textarea id="s-desc" className="input" rows={2} disabled={!editable} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field></div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-emerald-600" disabled={!editable} checked={f.zoneOnly} onChange={(e) => setF({ ...f, zoneOnly: e.target.checked })} />Trade only within our grid zone</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-emerald-600" disabled={!editable} checked={f.renew} onChange={(e) => setF({ ...f, renew: e.target.checked })} />Prefer renewable-only supply</label>
        <div className="flex justify-end md:col-span-3"><Button type="submit" disabled={!editable} loading={m.isPending}>Save settings</Button></div>
      </form>
    </Card>
  )
}
