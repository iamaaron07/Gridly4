import { describe, expect, it } from 'vitest'
import { qs } from '@/api/client'
import { rangeQuery } from '@/components/Filters'
import { fmtKwh, fmtMoney, isoToLocalInput, localInputToIso, titleCase } from '@/lib/format'
import { validateCommunity } from '@/pages/communities/CreateCommunity'

describe('format helpers', () => {
  it('formats energy and money in Indian locale', () => {
    expect(fmtKwh(1234567)).toBe('12,34,567 kWh')
    expect(fmtMoney(1500, 'INR')).toContain('1,500')
    expect(fmtKwh(null)).toBe('—')
  })
  it('round-trips IST datetime-local values', () => {
    const iso = localInputToIso('2026-12-03T10:00')
    expect(iso).toBe('2026-12-03T10:00:00+05:30')
    expect(isoToLocalInput('2026-12-03T04:30:00Z')).toBe('2026-12-03T10:00')
  })
  it('title-cases snake_case', () => expect(titleCase('awaiting_verification')).toBe('Awaiting Verification'))
})

describe('query string builder', () => {
  it('drops empty values', () => {
    expect(qs({ a: 1, b: '', c: undefined, d: false, e: null })).toBe('?a=1&d=false')
    expect(qs({})).toBe('')
  })
})

describe('rangeQuery', () => {
  it('computes presets relative to the latest data, not wall clock', () => {
    const r = rangeQuery({ preset: '7' }, '2026-12-02T10:30:00Z')
    expect(r.end).toBe('2026-12-02T10:30:00.000Z')
    expect(r.start).toBe('2026-11-25T10:30:00.000Z')
  })
  it('uses IST day bounds for custom ranges', () => {
    expect(rangeQuery({ preset: 'custom', start: '2026-11-01', end: '2026-11-30' })).toEqual({
      start: '2026-11-01T00:00:00+05:30', end: '2026-11-30T23:59:59+05:30' })
  })
  it('waits for an anchor before querying presets', () => expect(rangeQuery({ preset: '30' }, null)).toEqual({}))
})

describe('community form validation', () => {
  const base = { name: 'Alpha', community_type: 'residential', city: 'Pune', region: '', grid_zone: '', latitude: '', longitude: '',
    num_units: '10', solar_capacity_kw: '0', battery_capacity_kwh: '', retail_tariff_per_kwh: '8', export_tariff_per_kwh: '3',
    description: '', generate_demo_data: true }
  it('accepts a valid form (zero solar allowed)', () => expect(validateCommunity(base)).toEqual({}))
  it('rejects bad values', () => {
    const e = validateCommunity({ ...base, name: '', num_units: '0', retail_tariff_per_kwh: '-1', latitude: '120' })
    expect(Object.keys(e).sort()).toEqual(['latitude', 'name', 'num_units', 'retail_tariff_per_kwh'])
  })
})
