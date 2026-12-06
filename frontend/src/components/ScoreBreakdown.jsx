import { CategoryBadge, ScoreRing } from './ui'

export default function ScoreBreakdown({ score, compact = false }) {
  if (!score) return null
  const items = score.explanation || []
  const total = score.total ?? score.total_score
  return (
    <div>
      <div className="mb-4 flex items-center gap-4">
        <ScoreRing score={total} size={compact ? 52 : 64} />
        <div>
          <div className="flex items-center gap-2">
            <span className="text-2xl font-semibold text-forest-950">{total}<span className="text-base text-slate-400">/100</span></span>
            <CategoryBadge category={score.category} />
          </div>
          <p className="text-xs text-slate-500">Hot ≥ 80 · Warm 50–79 · Cold &lt; 50 — rule-based, no LLM scoring</p>
        </div>
      </div>
      <div className="space-y-3">
        {items.map((e) => (
          <div key={e.criterion}>
            <div className="mb-1 flex justify-between text-sm">
              <span className="font-medium text-slate-700">{e.criterion}</span>
              <span className="font-semibold text-slate-800">{e.points}<span className="font-normal text-slate-400">/{e.max}</span></span>
            </div>
            <div className="h-2 rounded-full bg-slate-100">
              <div className="h-2 rounded-full bg-emerald-600 transition-all duration-700" style={{ width: `${(e.points / e.max) * 100}%` }} />
            </div>
            {!compact && <p className="mt-1 text-xs text-slate-500">{e.reason}</p>}
          </div>
        ))}
      </div>
    </div>
  )
}
