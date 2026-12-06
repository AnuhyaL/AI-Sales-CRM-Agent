import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle, ArrowRight, CheckCircle2, CircleDashed, Eye, GitBranch, Mail, Play, Sparkles, XCircle,
} from 'lucide-react'
import api, { errorMessage } from '../api/client'
import ScoreBreakdown from '../components/ScoreBreakdown'
import { EmptyState, Field, PageHeader, Pill, Spinner } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { SOURCES, label, money, timeAgo } from '../lib/format'
import useFetch from '../lib/useFetch'

const NODES = [
  ['lead_input', 'Lead input'], ['extract_information', 'Information extraction'], ['qualify_lead', 'Lead qualification'],
  ['score_lead', 'Lead scoring'], ['crm_update', 'CRM update'], ['generate_followup', 'Follow-up generation'],
  ['human_approval', 'Human approval'], ['final_response', 'Final response'],
]

const SAMPLES = [
  { label: 'Hot: e-commerce', data: { name: 'Olivia Bennett', email: 'olivia@greenbasket.example', phone: '+1 (512) 555-0123', location: '', budget: '',
    requirement: '', message: 'Hi, we run GreenBasket, a grocery chain in Austin. We need an e-commerce website with payment gateway and inventory sync. Budget is around $60,000 and it is approved. We want to launch within 2 weeks — please send a proposal.' } },
  { label: 'Warm: chatbot', data: { name: 'Marcus Reed', email: 'marcus@citycare.example', phone: '', location: 'Houston', budget: '',
    requirement: '', message: 'Interested in an AI chatbot for patient queries over SMS for our hospital. Planning to decide in the next 2-3 months.' } },
  { label: 'Missing info', data: { name: 'Chris Morgan', email: 'chris.m@example.com', phone: '', location: '', budget: '', requirement: '',
    message: 'Hello, I saw your ad. Please call me back.' } },
]

const EMPTY = { name: '', email: '', phone: '', location: '', budget: '', requirement: '', message: '', source: 'Manual' }

function NodeStatus({ step }) {
  if (!step) return <CircleDashed size={18} className="text-slate-300" />
  if (step.status === 'error') return <XCircle size={18} className="text-red-500" />
  if (step.status === 'skipped') return <AlertTriangle size={18} className="text-amber-500" />
  return <CheckCircle2 size={18} className="text-emerald-600" />
}

function Trace({ trace }) {
  const byNode = Object.fromEntries((trace || []).map((t) => [t.node, t]))
  return (
    <ol className="space-y-1">
      {NODES.map(([key, name], i) => {
        const step = byNode[key]
        return (
          <li key={key} className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm ${step ? 'bg-white' : 'opacity-60'}`}>
            <NodeStatus step={step} />
            <span className="w-5 text-xs text-slate-400">{i + 1}</span>
            <span className={`flex-1 ${step ? 'font-medium text-slate-800' : 'text-slate-500'}`}>{name}</span>
            <span className="text-xs text-slate-400">{step ? `${step.duration_ms} ms` : 'skipped by router'}</span>
          </li>
        )
      })}
    </ol>
  )
}

export default function Qualification() {
  const toast = useToast()
  const [form, setForm] = useState(EMPTY)
  const [result, setResult] = useState(null)
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState('')
  const [allowDup, setAllowDup] = useState(false)
  const runs = useFetch('/api/agent/runs?limit=8')
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const payload = () => {
    const p = { ...form, allow_duplicate: allowDup }
    Object.keys(p).forEach((k) => (p[k] === '' ? delete p[k] : null))
    if (p.budget) p.budget = Number(p.budget)
    return p
  }

  const run = async (mode) => {
    if (form.name.trim().length < 2 || form.message.trim().length < 5) {
      toast.error('Enter the customer name and their inquiry message')
      return
    }
    setBusy(mode)
    try {
      if (mode === 'preview') {
        const r = await api.post('/api/agent/preview', payload())
        setPreview(r.data); setResult(null)
      } else {
        const r = await api.post('/api/agent/qualify', payload())
        setResult(r.data); setPreview(null)
        if (r.data.status === 'duplicate') toast.info('Duplicate detected — inquiry added to the existing lead')
        else if (r.data.status === 'invalid' || r.data.status === 'failed') toast.error(r.data.message)
        else toast.success('Workflow complete — lead saved to CRM')
        runs.reload(true)
      }
    } catch (err) {
      toast.error(errorMessage(err, 'AI workflow failed'))
    } finally {
      setBusy('')
    }
  }

  const extraction = result?.extraction || preview?.analysis?.extraction
  const merged = preview?.analysis?.fields || result?.fields
  const score = result?.score || preview?.score
  const method = result?.extraction_method || preview?.analysis?.method

  return (
    <div className="fade-in">
      <PageHeader title="AI Qualification" subtitle="Paste a raw customer inquiry. The LangGraph agent extracts facts, scores the lead with transparent rules, updates the CRM and drafts a follow-up for your approval." />

      <div className="grid gap-6 xl:grid-cols-5">
        <div className="card p-5 xl:col-span-2">
          <div className="mb-4 flex flex-wrap gap-2">
            <span className="text-xs font-medium text-slate-500">Try a sample:</span>
            {SAMPLES.map((s) => <button key={s.label} className="rounded-full bg-forest-50 px-2.5 py-1 text-xs font-medium text-forest-800 hover:bg-forest-100"
              onClick={() => setForm({ ...EMPTY, ...s.data })}>{s.label}</button>)}
          </div>
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Customer name *"><input className="input" value={form.name} onChange={set('name')} /></Field>
              <Field label="Email"><input className="input" type="email" value={form.email} onChange={set('email')} /></Field>
              <Field label="Phone"><input className="input" value={form.phone} onChange={set('phone')} /></Field>
              <Field label="Source"><select className="input" value={form.source} onChange={set('source')}>{SOURCES.map((s) => <option key={s}>{s}</option>)}</select></Field>
              <Field label="Location (if given)"><input className="input" value={form.location} onChange={set('location')} /></Field>
              <Field label="Budget USD (if given)"><input className="input" type="number" min="0" value={form.budget} onChange={set('budget')} /></Field>
            </div>
            <Field label="Customer inquiry message *">
              <textarea className="input min-h-[160px]" value={form.message} onChange={set('message')} maxLength={5000}
                placeholder="Paste the email, chat or form message exactly as the customer wrote it…" />
            </Field>
            <label className="flex items-center gap-2 text-xs text-slate-600">
              <input type="checkbox" className="accent-emerald-600" checked={allowDup} onChange={(e) => setAllowDup(e.target.checked)} /> Allow duplicate (skip email/phone duplicate check)
            </label>
            <div className="flex gap-2">
              <button className="btn-secondary flex-1" onClick={() => run('preview')} disabled={!!busy}>{busy === 'preview' ? <Spinner size={16} /> : <Eye size={16} />} Preview score</button>
              <button className="btn-primary flex-1" onClick={() => run('run')} disabled={!!busy}>{busy === 'run' ? <Spinner size={16} className="!text-white" /> : <Play size={16} />} Run agent &amp; save</button>
            </div>
          </div>
        </div>

        <div className="space-y-6 xl:col-span-3">
          {!result && !preview && !busy && (
            <div className="card"><EmptyState icon={Sparkles} title="No analysis yet" description="Pick a sample or paste an inquiry, then preview the score or run the full agent workflow." /></div>
          )}
          {busy && <div className="card flex items-center justify-center gap-3 p-10 text-sm text-slate-500"><Spinner size={22} /> {busy === 'run' ? 'Running LangGraph workflow…' : 'Analysing inquiry…'}</div>}

          {result && !busy && (
            <div className={`card fade-in border-l-4 p-4 ${result.status === 'invalid' || result.status === 'failed' ? 'border-l-red-500' : result.status === 'duplicate' ? 'border-l-amber-500' : 'border-l-emerald-500'}`}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div><Pill className="bg-forest-50 text-forest-800">{label(result.status)}</Pill><p className="mt-2 text-sm text-slate-700">{result.message}</p></div>
                <div className="flex gap-2">
                  {result.lead_id && <Link className="btn-secondary" to={`/leads/${result.lead_id}`}>Open lead <ArrowRight size={14} /></Link>}
                  {result.email_draft_id && <Link className="btn-accent" to={`/emails?draft=${result.email_draft_id}`}><Mail size={14} /> Review email</Link>}
                </div>
              </div>
            </div>
          )}

          {(result || preview) && !busy && (
            <div className="grid gap-6 lg:grid-cols-2">
              <div className="card p-5">
                <h3 className="mb-4 font-semibold text-forest-950">Transparent score</h3>
                <ScoreBreakdown score={score} />
              </div>
              <div className="space-y-6">
                {result && (
                  <div className="card bg-slate-50/60 p-5">
                    <h3 className="mb-3 flex items-center gap-2 font-semibold text-forest-950"><GitBranch size={16} className="text-emerald-600" /> Agent execution trace</h3>
                    <Trace trace={result.trace} />
                  </div>
                )}
                {extraction && (
                  <div className="card p-5">
                    <div className="mb-3 flex items-center justify-between">
                      <h3 className="font-semibold text-forest-950">Extracted facts</h3>
                      <Pill className={method === 'llm' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}>{method === 'llm' ? 'LLM structured output' : 'Heuristic fallback'}</Pill>
                    </div>
                    <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                      {[['Service', merged?.service_category], ['Location', merged?.location], ['Budget', merged?.budget ? money(merged.budget) : null],
                        ['Intent', extraction.purchase_intent], ['Urgency', extraction.urgency], ['Timeline', extraction.timeline], ['Sentiment', extraction.sentiment]].map(([k, v]) => (
                        <div key={k}><dt className="text-xs text-slate-500">{k}</dt><dd className={v && v !== 'unknown' ? 'capitalize text-slate-800' : 'text-slate-400'}>{v || 'not stated'}</dd></div>
                      ))}
                    </dl>
                    {merged?.missing_info?.length > 0 && <div className="mt-3 flex flex-wrap gap-1.5"><span className="text-xs text-amber-700">Missing:</span>{merged.missing_info.map((m) => <Pill key={m} className="bg-amber-50 text-amber-800">{label(m)}</Pill>)}</div>}
                    <details className="mt-3"><summary className="cursor-pointer text-xs text-slate-500">View validated JSON</summary>
                      <pre className="mt-2 max-h-64 overflow-auto rounded-lg bg-forest-950 p-3 text-xs text-emerald-100">{JSON.stringify(extraction, null, 2)}</pre></details>
                  </div>
                )}
              </div>
            </div>
          )}

          <div className="card p-5">
            <h3 className="mb-3 font-semibold text-forest-950">Recent agent runs</h3>
            {runs.loading ? <Spinner /> : !runs.data?.length ? <p className="text-sm text-slate-500">No runs yet.</p> : (
              <ul className="divide-y divide-slate-100">{runs.data.map((r) => (
                <li key={r.run_id} className="flex items-center gap-3 py-2 text-sm">
                  {r.status === 'error' ? <XCircle size={16} className="text-red-500" /> : <CheckCircle2 size={16} className="text-emerald-600" />}
                  <span className="flex-1 truncate">{r.lead_id ? <Link className="font-medium text-slate-800 hover:text-emerald-700" to={`/leads/${r.lead_id}`}>{r.lead_name || `Lead #${r.lead_id}`}</Link> : <span className="text-slate-500">No lead created</span>}</span>
                  <span className="hidden text-xs text-slate-400 sm:inline">{r.steps.length} nodes · {r.steps.reduce((s, x) => s + x.duration_ms, 0)} ms</span>
                  <span className="text-xs text-slate-400">{timeAgo(r.started_at)}</span>
                </li>
              ))}</ul>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
