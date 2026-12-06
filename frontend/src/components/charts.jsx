/* Shared chart tokens and pieces (Recharts).
 * Lead categories are ordinal -> one-hue green ramp (validated: monotone L, light end >= 2:1 on surface).
 * Unordered categories (lead sources) -> categorical palette in fixed slot order, never cycled.
 */
export const CATEGORY_COLORS = { Hot: '#14532d', Warm: '#059669', Cold: '#5cc49a', Unscored: '#cbd5e1' }
export const SERIES = ['#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300', '#6250d6', '#e34948']
export const BRAND = '#17402b'
export const ACCENT = '#059669'
export const GRID = '#eef1ef'
export const AXIS = { fontSize: 12, fill: '#64748b' }

export function ChartTooltip({ active, payload, label, formatter = (v) => v, labelFormatter = (l) => l }) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-lg">
      {label !== undefined && <p className="mb-1 font-medium text-slate-800">{labelFormatter(label)}</p>}
      {payload.map((p) => (
        <p key={p.dataKey + p.name} className="flex items-center gap-2 text-slate-600">
          <span className="h-2 w-2 rounded-full" style={{ background: p.payload?.fill || p.color }} />
          {p.name}: <span className="font-semibold text-slate-800">{formatter(p.value, p)}</span>
        </p>
      ))}
    </div>
  )
}

export function Legend({ items }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
      {items.map((i) => (
        <span key={i.name} className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm" style={{ background: i.color }} /> {i.name}
          {i.value !== undefined && <span className="font-semibold text-slate-800">{i.value}</span>}
        </span>
      ))}
    </div>
  )
}

export function ChartCard({ title, subtitle, children, action, className = '' }) {
  return (
    <div className={`card p-5 ${className}`}>
      <div className="mb-4 flex items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold text-forest-950">{title}</h3>
          {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
        </div>
        {action}
      </div>
      {children}
    </div>
  )
}
