import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'
import { api } from '@/api/client'
import type { Community } from '@/api/types'
import { InfoNote } from '@/components/ui/domain'
import { Button, Field, Modal } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'

const TYPES = ['residential', 'campus', 'commercial', 'industrial', 'mixed']
const init = {
  name: '', community_type: 'residential', city: '', region: '', grid_zone: '', latitude: '', longitude: '',
  num_units: '100', solar_capacity_kw: '100', battery_capacity_kwh: '', retail_tariff_per_kwh: '8.5',
  export_tariff_per_kwh: '3.0', description: '', generate_demo_data: true,
}

export function validateCommunity(f: typeof init): Record<string, string> {
  const e: Record<string, string> = {}
  if (f.name.trim().length < 2) e.name = 'Name is required'
  if (f.city.trim().length < 2) e.city = 'City is required'
  const pos = (k: keyof typeof init, label: string, allowZero = false) => {
    const v = Number(f[k])
    if (f[k] === '' || Number.isNaN(v) || (allowZero ? v < 0 : v <= 0)) e[k] = `${label} must be ${allowZero ? '0 or more' : 'greater than 0'}`
  }
  pos('num_units', 'Units')
  pos('solar_capacity_kw', 'Solar capacity', true)
  pos('retail_tariff_per_kwh', 'Retail tariff')
  pos('export_tariff_per_kwh', 'Export tariff', true)
  if (f.battery_capacity_kwh && !(Number(f.battery_capacity_kwh) > 0)) e.battery_capacity_kwh = 'Must be greater than 0'
  if (f.latitude && (Number(f.latitude) < -90 || Number(f.latitude) > 90 || Number.isNaN(Number(f.latitude)))) e.latitude = 'Between -90 and 90'
  if (f.longitude && (Number(f.longitude) < -180 || Number(f.longitude) > 180 || Number.isNaN(Number(f.longitude)))) e.longitude = 'Between -180 and 180'
  return e
}

export function CreateCommunityModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [f, setF] = useState(init)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const qc = useQueryClient()
  const { refresh, setCommunityId } = useSession()
  const nav = useNavigate()
  const set = (k: keyof typeof init) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value })
  const m = useMutation({
    mutationFn: () => api<Community>('/communities', {
      body: {
        name: f.name.trim(), community_type: f.community_type, city: f.city.trim(), region: f.region.trim(), grid_zone: f.grid_zone.trim(),
        latitude: f.latitude ? Number(f.latitude) : null, longitude: f.longitude ? Number(f.longitude) : null,
        num_units: Number(f.num_units), solar_capacity_kw: Number(f.solar_capacity_kw),
        battery_capacity_kwh: f.battery_capacity_kwh ? Number(f.battery_capacity_kwh) : null,
        retail_tariff_per_kwh: Number(f.retail_tariff_per_kwh), export_tariff_per_kwh: Number(f.export_tariff_per_kwh),
        description: f.description, generate_demo_data: f.generate_demo_data,
      },
    }),
    onSuccess: (c) => {
      toast.success(`${c.name} created — you are its administrator`)
      qc.invalidateQueries({ queryKey: ['communities'] })
      refresh()
      setCommunityId(c.id)
      setF(init)
      onClose()
      nav(`/communities/${c.id}`)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const errs = validateCommunity(f)
    setErrors(errs)
    if (!Object.keys(errs).length) m.mutate()
  }
  return (
    <Modal open={open} onClose={onClose} title="Create a community" wide>
      <form onSubmit={submit} noValidate className="grid gap-4 md:grid-cols-2">
        <Field label="Community name" htmlFor="c-name" error={errors.name}><input id="c-name" className="input" value={f.name} onChange={set('name')} /></Field>
        <Field label="Type" htmlFor="c-type"><select id="c-type" className="input capitalize" value={f.community_type} onChange={set('community_type')}>{TYPES.map((t) => <option key={t}>{t}</option>)}</select></Field>
        <Field label="City" htmlFor="c-city" error={errors.city}><input id="c-city" className="input" value={f.city} onChange={set('city')} /></Field>
        <Field label="Region / state" htmlFor="c-region"><input id="c-region" className="input" value={f.region} onChange={set('region')} /></Field>
        <Field label="Grid zone / feeder" htmlFor="c-zone" hint="Used for network compatibility in matching"><input id="c-zone" className="input" value={f.grid_zone} onChange={set('grid_zone')} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Latitude" htmlFor="c-lat" error={errors.latitude}><input id="c-lat" className="input" inputMode="decimal" value={f.latitude} onChange={set('latitude')} /></Field>
          <Field label="Longitude" htmlFor="c-lon" error={errors.longitude}><input id="c-lon" className="input" inputMode="decimal" value={f.longitude} onChange={set('longitude')} /></Field>
        </div>
        <Field label="Households / buildings" htmlFor="c-units" error={errors.num_units}><input id="c-units" className="input" inputMode="numeric" value={f.num_units} onChange={set('num_units')} /></Field>
        <Field label="Solar capacity (kW)" htmlFor="c-solar" error={errors.solar_capacity_kw}><input id="c-solar" className="input" inputMode="decimal" value={f.solar_capacity_kw} onChange={set('solar_capacity_kw')} /></Field>
        <Field label="Battery capacity (kWh, optional)" htmlFor="c-bat" error={errors.battery_capacity_kwh}><input id="c-bat" className="input" inputMode="decimal" value={f.battery_capacity_kwh} onChange={set('battery_capacity_kwh')} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Retail tariff /kWh" htmlFor="c-retail" error={errors.retail_tariff_per_kwh}><input id="c-retail" className="input" inputMode="decimal" value={f.retail_tariff_per_kwh} onChange={set('retail_tariff_per_kwh')} /></Field>
          <Field label="Export tariff /kWh" htmlFor="c-export" error={errors.export_tariff_per_kwh}><input id="c-export" className="input" inputMode="decimal" value={f.export_tariff_per_kwh} onChange={set('export_tariff_per_kwh')} /></Field>
        </div>
        <div className="md:col-span-2"><Field label="Description" htmlFor="c-desc"><textarea id="c-desc" className="input" rows={2} value={f.description} onChange={set('description')} /></Field></div>
        <label className="flex items-start gap-2 text-sm md:col-span-2">
          <input type="checkbox" className="mt-1 accent-emerald-600" checked={f.generate_demo_data} onChange={(e) => setF({ ...f, generate_demo_data: e.target.checked })} />
          <span>Generate 120 days of <b>simulated</b> readings so dashboards and forecasts work immediately. The community will be flagged as demo; you can import real CSV data later (imported data replaces simulated hours).</span>
        </label>
        {!f.generate_demo_data && <div className="md:col-span-2"><InfoNote>Without data, dashboards will be empty until you import a CSV on the community page.</InfoNote></div>}
        <div className="flex justify-end gap-2 md:col-span-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={m.isPending}>Create community</Button>
        </div>
      </form>
    </Modal>
  )
}
