import { Link } from 'react-router-dom'
import {
  ArrowRight, CalendarClock, CheckCircle2, Flame, DollarSign, Percent, Plus, Snowflake, Sparkles, Sun, Target, UserPlus, Users,
} from 'lucide-react'
import { ChartCard } from '../components/charts'
import { FunnelChart, HorizontalBars, LeadDistributionChart, MonthlyChart, PipelineChart } from '../components/DashboardCharts'
import { CategoryBadge, EmptyState, ErrorState, PageHeader, Pill, Skeleton, StatCard } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { money, relativeDue, timeAgo } from '../lib/format'
import useFetch from '../lib/useFetch'

const ACTIVITY_STYLE = {
  ai_qualification: 'bg-emerald-50 text-emerald-700', email: 'bg-blue-50 text-blue-700', call: 'bg-violet-50 text-violet-700',
  status_change: 'bg-amber-50 text-amber-800', meeting: 'bg-pink-50 text-pink-700', note: 'bg-slate-100 text-slate-600',
  system: 'bg-slate-100 text-slate-600',
}

export default function Dashboard() {
  const { user } = useAuth()
  const { data, loading, error, reload } = useFetch('/api/analytics/dashboard?months=6')

  if (error) return <ErrorState message={error} onRetry={reload} />
  const k = data?.kpis

  return (
    <div className="fade-in">
      <PageHeader title={`Good ${new Date().getHours() < 12 ? 'morning' : new Date().getHours() < 17 ? 'afternoon' : 'evening'}, ${user?.full_name?.split(' ')[0]}`}
        subtitle="Here's what's happening across your sales pipeline today."
        actions={<>
          <Link to="/qualification" className="btn-secondary"><Sparkles size={16} /> Qualify inquiry</Link>
          <Link to="/leads?new=1" className="btn-primary"><Plus size={16} /> Add lead</Link>
        </>} />

      {loading || !k ? (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">{Array.from({ length: 10 }).map((_, i) => <Skeleton key={i} className="h-28" />)}</div>
      ) : (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
          <StatCard label="Total leads" value={k.total_leads} icon={Users} hint={`Avg score ${k.average_score}`} />
          <StatCard label="New leads" value={k.new_leads} icon={UserPlus} tone="slate" hint="Awaiting first contact" />
          <StatCard label="Hot leads" value={k.hot_leads} icon={Flame} tone="red" hint="Score 80–100" />
          <StatCard label="Warm leads" value={k.warm_leads} icon={Sun} tone="amber" hint="Score 50–79" />
          <StatCard label="Cold leads" value={k.cold_leads} icon={Snowflake} tone="sky" hint="Score 0–49" />
          <StatCard label="Qualified" value={k.qualified_leads} icon={Target} tone="emerald" hint="Qualified or further" />
          <StatCard label="Converted" value={k.converted_leads} icon={CheckCircle2} tone="emerald" hint={`${money(k.won_value, true)} won`} />
          <StatCard label="Conversion rate" value={`${k.conversion_rate}%`} icon={Percent} hint={`Win rate ${k.win_rate}% of closed`} />
          <StatCard label="Pipeline value" value={money(k.pipeline_value, true)} icon={DollarSign} hint="Open deals (stated budgets)" />
          <StatCard label="Lead sources" value={data.lead_sources.length} icon={ArrowRight} tone="slate" hint={`Top: ${data.lead_sources[0]?.name || '—'}`} />
        </div>
      )}

      {data && (
        <>
          <div className="mt-6 grid gap-6 xl:grid-cols-3">
            <ChartCard title="Monthly lead acquisition" subtitle="New leads vs. converted, last 6 months" className="xl:col-span-2">
              <MonthlyChart data={data.monthly} />
            </ChartCard>
            <ChartCard title="Lead distribution" subtitle="By AI qualification category">
              <LeadDistributionChart data={data.lead_distribution} />
            </ChartCard>
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-3">
            <ChartCard title="Conversion funnel" subtitle="Leads that reached each stage">
              <FunnelChart data={data.funnel} />
            </ChartCard>
            <ChartCard title="Sales pipeline" subtitle="Stated budget by status">
              <PipelineChart data={data.pipeline} />
            </ChartCard>
            <ChartCard title="Lead sources" subtitle="Where leads come from">
              <HorizontalBars data={data.lead_sources} />
            </ChartCard>
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-2">
            <ChartCard title="Recent activities" action={<Link to="/leads" className="text-xs font-medium text-emerald-700 hover:underline">All leads</Link>}>
              {data.recent_activities.length === 0 ? <EmptyState title="No activity yet" /> : (
                <ul className="divide-y divide-slate-100">
                  {data.recent_activities.map((a) => (
                    <li key={a.id} className="flex items-start gap-3 py-2.5">
                      <Pill className={ACTIVITY_STYLE[a.type] || ACTIVITY_STYLE.note}>{a.type.replace('_', ' ')}</Pill>
                      <div className="min-w-0 flex-1">
                        <Link to={`/leads/${a.lead_id}`} className="text-sm font-medium text-slate-800 hover:text-emerald-700">{a.lead_name}</Link>
                        <p className="truncate text-xs text-slate-500">{a.summary}</p>
                      </div>
                      <span className="whitespace-nowrap text-xs text-slate-400">{timeAgo(a.created_at)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </ChartCard>
            <ChartCard title="Upcoming follow-ups" action={<Link to="/follow-ups" className="text-xs font-medium text-emerald-700 hover:underline">Manage</Link>}>
              {data.upcoming_follow_ups.length === 0 ? <EmptyState icon={CalendarClock} title="No pending follow-ups" /> : (
                <ul className="divide-y divide-slate-100">
                  {data.upcoming_follow_ups.map((f) => (
                    <li key={f.id} className="flex items-center gap-3 py-2.5">
                      <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${f.is_overdue ? 'bg-red-50 text-red-600' : 'bg-forest-50 text-forest-700'}`}>
                        <CalendarClock size={16} />
                      </div>
                      <div className="min-w-0 flex-1">
                        <Link to={`/leads/${f.lead_id}`} className="text-sm font-medium text-slate-800 hover:text-emerald-700">{f.lead_name}</Link>
                        <p className="truncate text-xs text-slate-500">{f.title}</p>
                      </div>
                      <CategoryBadge category={f.category} />
                      <span className={`whitespace-nowrap text-xs ${f.is_overdue ? 'font-medium text-red-600' : 'text-slate-500'}`}>{relativeDue(f.due_date)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </ChartCard>
          </div>
        </>
      )}
    </div>
  )
}
