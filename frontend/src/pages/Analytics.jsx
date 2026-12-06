import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Download, RefreshCw } from 'lucide-react'
import { downloadFile } from '../api/client'
import { AXIS, BRAND, ChartCard, ChartTooltip, GRID } from '../components/charts'
import { FunnelChart, HorizontalBars, LeadDistributionChart, MonthlyChart, PipelineChart } from '../components/DashboardCharts'
import { ErrorState, PageHeader, PageLoader, StatCard, Tabs } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { dateTime, money } from '../lib/format'
import useFetch from '../lib/useFetch'

export default function Analytics() {
  const toast = useToast()
  const [months, setMonths] = useState('6')
  const { data, loading, error, reload } = useFetch(`/api/analytics/dashboard?months=${months}`)
  const scores = useFetch('/api/analytics/score-distribution')

  if (error) return <ErrorState message={error} onRetry={reload} />
  const k = data?.kpis

  return (
    <div className="fade-in">
      <PageHeader title="Analytics & Reports" subtitle={data ? `Computed live from CRM records · updated ${dateTime(data.generated_at)}` : 'Computed live from CRM records'}
        actions={<>
          <button className="btn-secondary" onClick={() => { reload(); scores.reload() }}><RefreshCw size={16} /> Refresh</button>
          <button className="btn-primary" onClick={() => downloadFile('/api/leads/export', 'leads-report.csv').catch(() => toast.error('Export failed'))}><Download size={16} /> Export CSV</button>
        </>} />

      <div className="mb-6 flex"><Tabs value={months} onChange={setMonths} tabs={[{ value: '3', label: '3 months' }, { value: '6', label: '6 months' }, { value: '12', label: '12 months' }]} /></div>

      {loading || !data ? <PageLoader /> : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <StatCard label="Conversion rate" value={`${k.conversion_rate}%`} hint={`${k.converted_leads} of ${k.total_leads} leads converted`} />
            <StatCard label="Win rate" value={`${k.win_rate}%`} hint="Converted ÷ (converted + lost)" />
            <StatCard label="Open pipeline" value={money(k.pipeline_value, true)} hint="Sum of stated budgets, open deals" />
            <StatCard label="Won value" value={money(k.won_value, true)} hint={`Average lead score ${k.average_score}`} />
          </div>

          <div className="mt-6 grid gap-6 xl:grid-cols-3">
            <ChartCard title="Lead acquisition trend" subtitle={`New and converted leads per month (by created date), last ${months} months`} className="xl:col-span-2">
              <MonthlyChart data={data.monthly} height={280} />
            </ChartCard>
            <ChartCard title="Lead distribution" subtitle="AI qualification categories"><LeadDistributionChart data={data.lead_distribution} /></ChartCard>
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-2">
            <ChartCard title="Lead score distribution" subtitle={`Average score ${scores.data?.average ?? '—'}`}>
              <div className="h-60">
                <ResponsiveContainer>
                  <BarChart data={scores.data?.buckets || []} margin={{ left: -20, right: 4 }} barCategoryGap={2}>
                    <CartesianGrid vertical={false} stroke={GRID} />
                    <XAxis dataKey="range" tick={AXIS} axisLine={false} tickLine={false} />
                    <YAxis allowDecimals={false} tick={AXIS} axisLine={false} tickLine={false} />
                    <Tooltip cursor={{ fill: '#f1f5f3' }} content={<ChartTooltip formatter={(v) => `${v} leads`} labelFormatter={(l) => `Score ${l}`} />} />
                    <Bar dataKey="count" name="Leads" fill={BRAND} radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>
            <ChartCard title="Conversion funnel" subtitle="Share of leads reaching each stage (% of previous)"><FunnelChart data={data.funnel} /></ChartCard>
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-3">
            <ChartCard title="Requested services"><HorizontalBars data={data.services} /></ChartCard>
            <ChartCard title="Top locations"><HorizontalBars data={data.locations} /></ChartCard>
            <ChartCard title="Lead sources"><HorizontalBars data={data.lead_sources} /></ChartCard>
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-2">
            <ChartCard title="Sales pipeline by stage" subtitle="Stated budget value"><PipelineChart data={data.pipeline} height={280} /></ChartCard>
            <ChartCard title="Pipeline table">
              <div className="overflow-x-auto">
                <table className="min-w-full text-sm">
                  <thead><tr className="border-b border-slate-100"><th className="th px-2">Stage</th><th className="th px-2 text-right">Leads</th><th className="th px-2 text-right">Value</th><th className="th px-2 text-right">Share</th></tr></thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.pipeline.map((p) => (
                      <tr key={p.status}><td className="px-2 py-2 text-slate-700">{p.status}</td><td className="px-2 py-2 text-right font-medium">{p.count}</td>
                        <td className="px-2 py-2 text-right">{money(p.value)}</td><td className="px-2 py-2 text-right text-slate-500">{k.total_leads ? Math.round((p.count / k.total_leads) * 100) : 0}%</td></tr>
                    ))}
                    <tr className="font-semibold"><td className="px-2 py-2">Total</td><td className="px-2 py-2 text-right">{k.total_leads}</td>
                      <td className="px-2 py-2 text-right">{money(data.pipeline.reduce((s, p) => s + p.value, 0))}</td><td className="px-2 py-2 text-right">100%</td></tr>
                  </tbody>
                </table>
              </div>
            </ChartCard>
          </div>
        </>
      )}
    </div>
  )
}
