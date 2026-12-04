import { CalendarRange } from 'lucide-react'
import { useMemo, useState } from 'react'
import { cn } from '@/lib/format'

export type Granularity = 'hourly' | 'daily' | 'weekly' | 'monthly'
export interface RangeValue { preset: string; start?: string; end?: string }

const PRESETS = [
  { value: '7', label: '7D' },
  { value: '30', label: '30D' },
  { value: '90', label: '90D' },
  { value: 'custom', label: 'Custom' },
]

/**
 * Date range filter. Presets are relative to the latest available data (backend default),
 * so `start` is computed from `anchorEnd` (the data's end) when provided.
 */
export function useRange(defaultDays = '30') {
  const [range, setRange] = useState<RangeValue>({ preset: defaultDays })
  return { range, setRange }
}

export function rangeQuery(range: RangeValue, anchorEnd?: string | null): { start?: string; end?: string } {
  if (range.preset === 'custom') {
    return {
      start: range.start ? `${range.start}T00:00:00+05:30` : undefined,
      end: range.end ? `${range.end}T23:59:59+05:30` : undefined,
    }
  }
  if (!anchorEnd) return {}
  const end = new Date(anchorEnd)
  const start = new Date(end.getTime() - Number(range.preset) * 86400_000)
  return { start: start.toISOString(), end: end.toISOString() }
}

export function RangePicker({ value, onChange }: { value: RangeValue; onChange: (v: RangeValue) => void }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <div className="inline-flex rounded-lg border border-paper-200 bg-white p-0.5 shadow-sm" role="group" aria-label="Date range">
        {PRESETS.map((p) => (
          <button key={p.value} onClick={() => onChange({ ...value, preset: p.value })} aria-pressed={value.preset === p.value}
            className={cn('rounded-md px-2.5 py-1 text-xs font-medium', value.preset === p.value ? 'bg-forest-900 text-white' : 'text-charcoal-600 hover:bg-paper-100')}>
            {p.label}
          </button>
        ))}
      </div>
      {value.preset === 'custom' && (
        <div className="flex items-center gap-1.5 text-xs">
          <CalendarRange className="h-4 w-4 text-charcoal-400" />
          <input aria-label="Start date" type="date" className="input w-auto py-1 text-xs" value={value.start ?? ''} onChange={(e) => onChange({ ...value, start: e.target.value })} />
          <span>–</span>
          <input aria-label="End date" type="date" className="input w-auto py-1 text-xs" value={value.end ?? ''} onChange={(e) => onChange({ ...value, end: e.target.value })} />
        </div>
      )}
    </div>
  )
}

export function GranularityPicker({ value, onChange, options = ['daily', 'weekly', 'monthly'] }:
  { value: Granularity; onChange: (g: Granularity) => void; options?: Granularity[] }) {
  return (
    <div className="inline-flex rounded-lg border border-paper-200 bg-white p-0.5 shadow-sm" role="group" aria-label="Granularity">
      {options.map((g) => (
        <button key={g} onClick={() => onChange(g)} aria-pressed={value === g}
          className={cn('rounded-md px-2.5 py-1 text-xs font-medium capitalize', value === g ? 'bg-emerald-600 text-white' : 'text-charcoal-600 hover:bg-paper-100')}>
          {g}
        </button>
      ))}
    </div>
  )
}

export function useSeriesToggle<T extends string>(all: T[]) {
  const [on, setOn] = useState<Set<T>>(new Set(all))
  return useMemo(() => ({
    has: (k: T) => on.has(k),
    toggle: (k: T) => setOn((s) => { const n = new Set(s); if (n.has(k)) { if (n.size > 1) n.delete(k) } else n.add(k); return n }),
  }), [on])
}

export function SeriesToggle<T extends string>({ items, state }: { items: { key: T; label: string; color: string }[]; state: { has: (k: T) => boolean; toggle: (k: T) => void } }) {
  return (
    <div className="flex flex-wrap gap-1.5" role="group" aria-label="Series">
      {items.map((it) => (
        <button key={it.key} onClick={() => state.toggle(it.key)} aria-pressed={state.has(it.key)}
          className={cn('inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium',
            state.has(it.key) ? 'border-paper-200 bg-white text-charcoal' : 'border-dashed border-paper-200 text-charcoal-300')}>
          <span className="h-2 w-2 rounded-full" style={{ background: state.has(it.key) ? it.color : '#d6d3c8' }} />{it.label}
        </button>
      ))}
    </div>
  )
}
