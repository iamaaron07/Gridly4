import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export const cn = (...v: ClassValue[]) => twMerge(clsx(v))

const TZ = 'Asia/Kolkata'

export const fmtNum = (v: number | null | undefined, digits = 0) =>
  v === null || v === undefined || Number.isNaN(v) ? '—' : v.toLocaleString('en-IN', { maximumFractionDigits: digits, minimumFractionDigits: digits })

export const fmtKwh = (v: number | null | undefined, digits = 0) => (v === null || v === undefined ? '—' : `${fmtNum(v, digits)} kWh`)

export const fmtMoney = (v: number | null | undefined, currency = 'INR', digits = 0) =>
  v === null || v === undefined ? '—' : new Intl.NumberFormat('en-IN', { style: 'currency', currency, maximumFractionDigits: digits, minimumFractionDigits: digits }).format(v)

export const fmtDateTime = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString('en-IN', { timeZone: TZ, day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }) : '—'

export const fmtDate = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleDateString('en-IN', { timeZone: TZ, day: '2-digit', month: 'short', year: 'numeric' }) : '—'

export const fmtHour = (iso: string) =>
  new Date(iso).toLocaleString('en-IN', { timeZone: TZ, day: '2-digit', month: 'short', hour: '2-digit', hour12: false }) + 'h'

export function axisLabel(iso: string, granularity: string) {
  const d = new Date(iso)
  if (granularity === 'hourly') return d.toLocaleString('en-IN', { timeZone: TZ, hour: '2-digit', day: '2-digit', hour12: false })
  if (granularity === 'monthly') return d.toLocaleDateString('en-IN', { timeZone: TZ, month: 'short', year: '2-digit' })
  return d.toLocaleDateString('en-IN', { timeZone: TZ, day: '2-digit', month: 'short' })
}

export const titleCase = (s: string) => s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())

/** Convert a value from <input type="datetime-local"> (interpreted in IST) to ISO with offset. */
export function localInputToIso(v: string): string {
  return v ? `${v}:00+05:30` : ''
}

/** ISO → value for <input type="datetime-local"> shown in IST. */
export function isoToLocalInput(iso: string): string {
  const d = new Date(new Date(iso).getTime() + 5.5 * 3600_000)
  return d.toISOString().slice(0, 16)
}
