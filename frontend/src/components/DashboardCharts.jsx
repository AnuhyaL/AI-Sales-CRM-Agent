import {
  Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { ACCENT, AXIS, BRAND, CATEGORY_COLORS, ChartTooltip, GRID, Legend } from './charts'
import { money } from '../lib/format'

const monthLabel = (m) => new Date(m + '-01T00:00:00').toLocaleDateString('en-US', { month: 'short', year: '2-digit' })

export function LeadDistributionChart({ data }) {
  const total = data.reduce((s, d) => s + d.value, 0)
  return (
    <div className="flex flex-col items-center gap-4 sm:flex-row">
      <div className="relative h-48 w-48 shrink-0">
        <ResponsiveContainer>
          <PieChart>
            <Pie data={data} dataKey="value" nameKey="name" innerRadius={58} outerRadius={84} paddingAngle={2}
              stroke="#fff" strokeWidth={2} cornerRadius={4}>
              {data.map((d) => <Cell key={d.name} fill={CATEGORY_COLORS[d.name]} />)}
            </Pie>
            <Tooltip content={<ChartTooltip formatter={(v) => `${v} leads (${total ? Math.round((v / total) * 100) : 0}%)`} />} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-2xl font-semibold text-forest-950">{total}</span>
          <span className="text-xs text-slate-500">leads</span>
        </div>
      </div>
      <div className="w-full min-w-[150px] space-y-2">
        {data.map((d) => (
          <div key={d.name} className="flex items-center justify-between gap-4 rounded-lg bg-slate-50 px-3 py-2 text-sm">
            <span className="flex items-center gap-2 text-slate-600">
              <span className="h-2.5 w-2.5 rounded-sm" style={{ background: CATEGORY_COLORS[d.name] }} />{d.name}
            </span>
            <span className="font-semibold text-slate-800">{d.value}
              <span className="ml-1 text-xs font-normal text-slate-400">{total ? Math.round((d.value / total) * 100) : 0}%</span>
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

export function MonthlyChart({ data, height = 240 }) {
  return (
    <>
      <div className="mb-3"><Legend items={[{ name: 'New leads', color: BRAND }, { name: 'Converted', color: ACCENT }]} /></div>
      <div style={{ height }}>
        <ResponsiveContainer>
          <BarChart data={data} barGap={2} margin={{ left: -20, right: 4, top: 4 }}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="month" tickFormatter={monthLabel} tick={AXIS} axisLine={false} tickLine={false} />
            <YAxis allowDecimals={false} tick={AXIS} axisLine={false} tickLine={false} />
            <Tooltip cursor={{ fill: '#f1f5f3' }} content={<ChartTooltip labelFormatter={monthLabel} />} />
            <Bar dataKey="leads" name="New leads" fill={BRAND} radius={[4, 4, 0, 0]} maxBarSize={22} />
            <Bar dataKey="converted" name="Converted" fill={ACCENT} radius={[4, 4, 0, 0]} maxBarSize={22} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </>
  )
}

// Funnel stages are ordinal: one green hue stepping lighter down the funnel
const FUNNEL_COLORS = ['#14532d', '#17663a', '#047857', '#059669', '#2fae80', '#5cc49a']

export function FunnelChart({ data }) {
  const max = Math.max(...data.map((d) => d.count), 1)
  return (
    <div className="space-y-2.5">
      {data.map((d, i) => {
        const prev = i > 0 ? data[i - 1].count : null
        const rate = prev ? Math.round((d.count / prev) * 100) : null
        return (
          <div key={d.stage} className="group" title={`${d.stage}: ${d.count} leads${rate !== null ? ` (${rate}% of previous stage)` : ''}`}>
            <div className="mb-1 flex justify-between text-xs">
              <span className="text-slate-600">{d.stage}</span>
              <span className="font-semibold text-slate-800">{d.count}{rate !== null && <span className="ml-1.5 font-normal text-slate-400">{rate}%</span>}</span>
            </div>
            <div className="h-3 rounded bg-slate-100">
              <div className="h-3 rounded transition-all duration-700 group-hover:opacity-80"
                style={{ width: `${Math.max((d.count / max) * 100, d.count ? 2 : 0)}%`, background: FUNNEL_COLORS[i] }} />
            </div>
          </div>
        )
      })}
    </div>
  )
}

export function PipelineChart({ data, height = 240 }) {
  return (
    <div style={{ height }}>
      <ResponsiveContainer>
        <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16 }}>
          <CartesianGrid horizontal={false} stroke={GRID} />
          <XAxis type="number" tickFormatter={(v) => money(v, true)} tick={AXIS} axisLine={false} tickLine={false} />
          <YAxis type="category" dataKey="status" width={96} tick={AXIS} axisLine={false} tickLine={false} />
          <Tooltip cursor={{ fill: '#f1f5f3' }}
            content={<ChartTooltip formatter={(v, p) => `${money(v)} · ${p.payload.count} leads`} />} />
          <Bar dataKey="value" name="Pipeline value" fill={ACCENT} radius={[0, 4, 4, 0]} maxBarSize={18} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function HorizontalBars({ data, color = BRAND, unit = 'leads', height }) {
  return (
    <div style={{ height: height || Math.max(120, data.length * 34) }}>
      <ResponsiveContainer>
        <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24 }}>
          <CartesianGrid horizontal={false} stroke={GRID} />
          <XAxis type="number" allowDecimals={false} tick={AXIS} axisLine={false} tickLine={false} />
          <YAxis type="category" dataKey="name" width={130} tick={AXIS} axisLine={false} tickLine={false} />
          <Tooltip cursor={{ fill: '#f1f5f3' }} content={<ChartTooltip formatter={(v) => `${v} ${unit}`} />} />
          <Bar dataKey="value" name="Count" fill={color} radius={[0, 4, 4, 0]} maxBarSize={18} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
