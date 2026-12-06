import { useEffect } from 'react'
import { AlertTriangle, Flame, Inbox, Loader2, Snowflake, Sun, X } from 'lucide-react'

export function Spinner({ size = 18, className = '' }) {
  return <Loader2 size={size} className={`animate-spin text-emerald-600 ${className}`} />
}

export function PageLoader({ label = 'Loading…' }) {
  return (
    <div className="flex h-64 items-center justify-center gap-3 text-sm text-slate-500">
      <Spinner size={22} /> {label}
    </div>
  )
}

export function Skeleton({ className = '' }) {
  return <div className={`animate-pulse rounded-lg bg-slate-100 ${className}`} />
}

export function EmptyState({ icon: Icon = Inbox, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <div className="mb-3 rounded-full bg-forest-50 p-3 text-forest-600"><Icon size={22} /></div>
      <p className="font-medium text-slate-800">{title}</p>
      {description && <p className="mt-1 max-w-sm text-sm text-slate-500">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="card flex flex-col items-center gap-3 p-10 text-center">
      <AlertTriangle className="text-red-500" />
      <p className="text-sm text-slate-700">{message}</p>
      {onRetry && <button className="btn-secondary" onClick={onRetry}>Try again</button>}
    </div>
  )
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-forest-950">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

const CATEGORY_STYLE = {
  Hot: { cls: 'bg-red-50 text-red-700 ring-red-200', icon: Flame },
  Warm: { cls: 'bg-amber-50 text-amber-800 ring-amber-200', icon: Sun },
  Cold: { cls: 'bg-sky-50 text-sky-700 ring-sky-200', icon: Snowflake },
}

export function CategoryBadge({ category }) {
  if (!category) return <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-500">Unscored</span>
  const s = CATEGORY_STYLE[category]
  const Icon = s.icon
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${s.cls}`}>
      <Icon size={12} /> {category}
    </span>
  )
}

const STATUS_STYLE = {
  New: 'bg-slate-100 text-slate-700',
  Contacted: 'bg-blue-50 text-blue-700',
  Qualified: 'bg-emerald-50 text-emerald-700',
  'Proposal Sent': 'bg-violet-50 text-violet-700',
  Negotiation: 'bg-amber-50 text-amber-800',
  Converted: 'bg-forest-800 text-white',
  Lost: 'bg-red-50 text-red-700',
}

export function StatusBadge({ status }) {
  return <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_STYLE[status] || 'bg-slate-100'}`}>{status}</span>
}

export function Pill({ children, className = 'bg-slate-100 text-slate-600' }) {
  return <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${className}`}>{children}</span>
}

export function ScoreRing({ score, size = 44 }) {
  const value = score ?? 0
  const r = (size - 6) / 2
  const c = 2 * Math.PI * r
  const color = value >= 80 ? '#14532d' : value >= 50 ? '#059669' : '#5cc49a'
  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }} title={`Score ${score ?? '—'}/100`}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} stroke="#e8efeb" strokeWidth="5" fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth="5" fill="none" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - value / 100)} style={{ transition: 'stroke-dashoffset .6s ease' }} />
      </svg>
      <span className="absolute text-xs font-semibold text-slate-800">{score ?? '—'}</span>
    </div>
  )
}

export function Modal({ open, onClose, title, children, footer, size = 'max-w-lg' }) {
  useEffect(() => {
    if (!open) return
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-forest-950/40 p-0 backdrop-blur-[2px] sm:items-center sm:p-4" onMouseDown={onClose}>
      <div className={`fade-in flex max-h-[92vh] w-full ${size} flex-col rounded-t-2xl bg-white shadow-xl sm:rounded-2xl`}
        onMouseDown={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label={title}>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <h2 className="font-semibold text-forest-950">{title}</h2>
          <button className="btn-ghost p-1.5" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>
        <div className="overflow-y-auto px-5 py-4">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-slate-100 px-5 py-3">{footer}</div>}
      </div>
    </div>
  )
}

export function ConfirmDialog({ open, title, message, confirmLabel = 'Confirm', danger = false, busy = false, onConfirm, onCancel }) {
  return (
    <Modal open={open} onClose={onCancel} title={title} size="max-w-md"
      footer={<>
        <button className="btn-secondary" onClick={onCancel} disabled={busy}>Cancel</button>
        <button className={danger ? 'btn-danger' : 'btn-primary'} onClick={onConfirm} disabled={busy}>
          {busy && <Spinner size={14} className="!text-white" />} {confirmLabel}
        </button>
      </>}>
      <p className="text-sm text-slate-600">{message}</p>
    </Modal>
  )
}

export function StatCard({ label, value, icon: Icon, hint, tone = 'forest' }) {
  const tones = {
    forest: 'bg-forest-50 text-forest-700', emerald: 'bg-emerald-50 text-emerald-700', red: 'bg-red-50 text-red-600',
    amber: 'bg-amber-50 text-amber-700', sky: 'bg-sky-50 text-sky-700', slate: 'bg-slate-100 text-slate-600',
  }
  return (
    <div className="card p-4 transition hover:-translate-y-0.5 hover:shadow-md">
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
        {Icon && <span className={`rounded-lg p-1.5 ${tones[tone]}`}><Icon size={16} /></span>}
      </div>
      <p className="mt-2 text-2xl font-semibold tracking-tight text-forest-950">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  )
}

export function Field({ label, error, children, hint }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      {children}
      {error ? <span className="mt-1 block text-xs text-red-600">{error}</span>
        : hint ? <span className="mt-1 block text-xs text-slate-400">{hint}</span> : null}
    </label>
  )
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="flex gap-1 overflow-x-auto rounded-xl bg-slate-100 p-1">
      {tabs.map((t) => (
        <button key={t.value} onClick={() => onChange(t.value)}
          className={`whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium transition ${value === t.value ? 'bg-white text-forest-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'}`}>
          {t.label}{t.count !== undefined && <span className="ml-1.5 text-xs text-slate-400">{t.count}</span>}
        </button>
      ))}
    </div>
  )
}
