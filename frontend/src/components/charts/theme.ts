// Chart palette: validated for contrast on white; consumption/generation pairing stays consistent app-wide.
export const C = {
  consumption: '#1f2421', // charcoal – demand
  generation: '#10b981', // emerald – solar
  surplus: '#a3d12e', // lime
  deficit: '#e0763a', // amber/orange
  forecast: '#047857',
  band: '#a7f3d0',
  money: '#235e45',
  savings: '#a3d12e',
  baseline: '#a8b0ac',
  battery: '#0ea5a4',
  carbon: '#059669',
  grid: '#eceae2',
}

export const axisProps = { tickLine: false, axisLine: false, tickMargin: 6 } as const
export const gridProps = { stroke: C.grid, strokeDasharray: '3 3', vertical: false } as const
export const tooltipStyle = {
  contentStyle: { borderRadius: 12, border: '1px solid #e6e3d7', boxShadow: '0 8px 24px -12px rgba(15,42,31,.3)', fontSize: 12 },
  labelStyle: { fontWeight: 600, color: '#0f2a1f' },
}
