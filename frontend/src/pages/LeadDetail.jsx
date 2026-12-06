import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  AlertCircle, ArrowLeft, Bot, Building2, CalendarClock, CalendarPlus, Mail, MapPin, MessageSquare, Pencil, Phone,
  RefreshCw, Sparkles, Trash2, Wallet,
} from 'lucide-react'
import api, { errorMessage } from '../api/client'
import LeadForm, { toPayload, validateLead } from '../components/LeadForm'
import ScoreBreakdown from '../components/ScoreBreakdown'
import {
  CategoryBadge, ConfirmDialog, EmptyState, ErrorState, Field, Modal, PageLoader, Pill, Spinner, StatusBadge,
} from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { STATUSES, date, dateTime, label, money, relativeDue } from '../lib/format'
import useFetch from '../lib/useFetch'

const TYPE_STYLE = {
  ai_qualification: 'bg-emerald-50 text-emerald-700', email: 'bg-blue-50 text-blue-700', call: 'bg-violet-50 text-violet-700',
  status_change: 'bg-amber-50 text-amber-800', meeting: 'bg-pink-50 text-pink-700', note: 'bg-slate-100 text-slate-700',
  system: 'bg-slate-100 text-slate-500',
}
const LEVEL_STYLE = { high: 'bg-emerald-50 text-emerald-700', medium: 'bg-amber-50 text-amber-800', low: 'bg-slate-100 text-slate-600', unknown: 'bg-slate-100 text-slate-400' }
const SENTIMENT_STYLE = { positive: 'bg-emerald-50 text-emerald-700', neutral: 'bg-slate-100 text-slate-600', negative: 'bg-red-50 text-red-700' }

function InfoRow({ icon: Icon, label: l, children }) {
  return (
    <div className="flex items-start gap-3 py-2">
      <Icon size={16} className="mt-0.5 shrink-0 text-slate-400" />
      <div className="min-w-0"><p className="text-xs text-slate-500">{l}</p><div className="break-words text-sm text-slate-800">{children || '—'}</div></div>
    </div>
  )
}

export default function LeadDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const { can } = useAuth()
  const { data, loading, error, reload } = useFetch(`/api/leads/${id}`)
  const [busy, setBusy] = useState('')
  const [editOpen, setEditOpen] = useState(false)
  const [editForm, setEditForm] = useState(null)
  const [editErrors, setEditErrors] = useState({})
  const [note, setNote] = useState({ type: 'note', summary: '' })
  const [followOpen, setFollowOpen] = useState(false)
  const [follow, setFollow] = useState({ title: '', type: 'call', due_date: '', notes: '' })
  const [statusChange, setStatusChange] = useState(null)
  const [confirmDelete, setConfirmDelete] = useState(false)

  if (loading) return <PageLoader />
  if (error) return <ErrorState message={error} onRetry={reload} />
  const { lead, scores, interactions, follow_ups: followUps, email_drafts: drafts, owner } = data
  const latest = scores[0]

  const act = async (key, fn, success) => {
    setBusy(key)
    try {
      const r = await fn()
      if (success) toast.success(typeof success === 'function' ? success(r) : success)
      await reload(true)
      return r
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy('')
    }
  }

  const requalify = () => act('qualify', () => api.post(`/api/leads/${id}/qualify`),
    (r) => `Re-qualified: ${r.data.workflow.score?.total}/100 (${r.data.workflow.score?.category})`)

  const changeStatus = () => act('status', () => api.patch(`/api/leads/${id}/status`, statusChange), `Status updated to ${statusChange.status}`)
    .then(() => setStatusChange(null))

  const saveEdit = async () => {
    const errs = validateLead(editForm)
    setEditErrors(errs)
    if (Object.keys(errs).length) return
    const payload = toPayload(editForm)
    ;['company', 'location', 'requirement', 'message', 'phone', 'email', 'budget'].forEach((k) => { if (!(k in payload)) payload[k] = null })
    const r = await act('edit', () => api.patch(`/api/leads/${id}`, payload), 'Lead updated')
    if (r) setEditOpen(false)
  }

  const addNote = async (e) => {
    e.preventDefault()
    if (!note.summary.trim()) return
    const r = await act('note', () => api.post(`/api/leads/${id}/interactions`, note), 'Interaction logged')
    if (r) setNote({ type: 'note', summary: '' })
  }

  const openFollowUp = async () => {
    const r = await api.get(`/api/follow-ups/suggest-date?lead_id=${id}`).catch(() => null)
    setFollow({ title: `Follow up with ${lead.name.split(' ')[0]}`, type: lead.category === 'Hot' ? 'call' : 'email', due_date: r?.data.due_date || '', notes: '', reason: r?.data.reason })
    setFollowOpen(true)
  }

  const saveFollowUp = async () => {
    const { reason, ...payload } = follow
    const r = await act('follow', () => api.post('/api/follow-ups', { ...payload, lead_id: Number(id), due_date: payload.due_date || null }), 'Follow-up scheduled')
    if (r) setFollowOpen(false)
  }

  const generateEmail = (purpose) => act('email', () => api.post('/api/emails/generate', { lead_id: Number(id), purpose }),
    'Email draft generated — review it in Email Automation')

  const doDelete = async () => {
    setBusy('delete')
    try {
      await api.delete(`/api/leads/${id}?confirm=true`)
      toast.success('Lead deleted')
      navigate('/leads')
    } catch (err) {
      toast.error(errorMessage(err))
      setBusy('')
    }
  }

  return (
    <div className="fade-in">
      <Link to="/leads" className="mb-4 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-forest-800"><ArrowLeft size={16} /> Back to leads</Link>

      <div className="card mb-6 p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-center gap-4">
            <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-forest-800 text-lg font-semibold text-white">
              {lead.name.split(' ').map((p) => p[0]).slice(0, 2).join('')}
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl font-semibold text-forest-950">{lead.name}</h1>
                <CategoryBadge category={lead.category} />
                <StatusBadge status={lead.status} />
              </div>
              <p className="text-sm text-slate-500">{[lead.company, lead.service_category, lead.location].filter(Boolean).join(' · ') || 'No details yet'}</p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <select className="input w-auto" value={lead.status} onChange={(e) => setStatusChange({ status: e.target.value, note: '' })} aria-label="Change status">
              {STATUSES.map((s) => <option key={s}>{s}</option>)}
            </select>
            <button className="btn-secondary" onClick={requalify} disabled={busy === 'qualify'}>
              {busy === 'qualify' ? <Spinner size={16} /> : <RefreshCw size={16} />} Re-qualify
            </button>
            <button className="btn-secondary" onClick={() => { setEditForm({ ...Object.fromEntries(Object.entries(lead).map(([k, v]) => [k, v ?? ''])) }); setEditErrors({}); setEditOpen(true) }}>
              <Pencil size={16} /> Edit
            </button>
            <Link to={`/assistant?lead=${lead.id}`} className="btn-secondary"><Bot size={16} /> Ask AI</Link>
            {can('admin', 'manager') && <button className="btn-secondary text-red-600 hover:bg-red-50" onClick={() => setConfirmDelete(true)} aria-label="Delete lead"><Trash2 size={16} /></button>}
          </div>
        </div>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6">
          <div className="card p-5">
            <h2 className="mb-2 font-semibold text-forest-950">Customer profile</h2>
            <div className="divide-y divide-slate-100">
              <InfoRow icon={Mail} label="Email">{lead.email && <a className="text-emerald-700 hover:underline" href={`mailto:${lead.email}`}>{lead.email}</a>}</InfoRow>
              <InfoRow icon={Phone} label="Phone">{lead.phone}</InfoRow>
              <InfoRow icon={Building2} label="Company">{lead.company}</InfoRow>
              <InfoRow icon={MapPin} label="Location">{lead.location}</InfoRow>
              <InfoRow icon={Wallet} label="Budget">{lead.budget ? money(lead.budget) : null}</InfoRow>
              <InfoRow icon={Sparkles} label="Requirement">{lead.requirement}</InfoRow>
              <InfoRow icon={MessageSquare} label="Customer message">{lead.message && <span className="whitespace-pre-line">{lead.message}</span>}</InfoRow>
            </div>
            <div className="mt-3 flex flex-wrap gap-2 text-xs text-slate-500">
              <Pill>Source: {lead.source}</Pill><Pill>Owner: {owner?.full_name || 'Unassigned'}</Pill><Pill>Created {date(lead.created_at)}</Pill>
              {lead.last_contacted_at && <Pill>Last contact {date(lead.last_contacted_at)}</Pill>}
            </div>
          </div>

          <div className="card p-5">
            <h2 className="mb-3 flex items-center gap-2 font-semibold text-forest-950"><Sparkles size={16} className="text-emerald-600" /> AI lead understanding</h2>
            {lead.intent ? (
              <>
                <div className="grid grid-cols-3 gap-2 text-center">
                  {[['Intent', lead.intent, LEVEL_STYLE], ['Urgency', lead.urgency, LEVEL_STYLE], ['Sentiment', lead.sentiment, SENTIMENT_STYLE]].map(([l, v, s]) => (
                    <div key={l} className="rounded-xl bg-slate-50 p-2">
                      <p className="text-[11px] uppercase tracking-wide text-slate-500">{l}</p>
                      <span className={`mt-1 inline-block rounded-full px-2 py-0.5 text-xs font-medium capitalize ${s[v] || ''}`}>{v}</span>
                    </div>
                  ))}
                </div>
                {lead.ai_summary && <p className="mt-3 text-sm text-slate-600">{lead.ai_summary}</p>}
                {lead.missing_info?.length > 0 && (
                  <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3">
                    <p className="flex items-center gap-1.5 text-xs font-medium text-amber-900"><AlertCircle size={14} /> Missing information</p>
                    <div className="mt-2 flex flex-wrap gap-1.5">{lead.missing_info.map((m) => <Pill key={m} className="bg-white text-amber-800 ring-1 ring-amber-200">{label(m)}</Pill>)}</div>
                    {lead.email && <button className="btn-secondary mt-3 w-full text-xs" onClick={() => generateEmail('info_request')} disabled={busy === 'email'}>Draft email requesting details</button>}
                  </div>
                )}
              </>
            ) : <EmptyState icon={Sparkles} title="Not analysed yet" action={<button className="btn-accent" onClick={requalify}>Run AI qualification</button>} />}
          </div>
        </div>

        <div className="space-y-6">
          <div className="card p-5">
            <h2 className="mb-4 font-semibold text-forest-950">Lead score breakdown</h2>
            {latest ? <ScoreBreakdown score={latest} /> : <EmptyState title="No score yet" description="Run AI qualification to score this lead." />}
            {latest && <p className="mt-4 text-xs text-slate-400">Scored {dateTime(latest.created_at)} · extraction: {latest.method}</p>}
            {scores.length > 1 && (
              <div className="mt-4 border-t border-slate-100 pt-3">
                <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">Score history</p>
                <div className="space-y-1">{scores.slice(0, 5).map((s) => (
                  <div key={s.id} className="flex justify-between text-xs text-slate-600"><span>{dateTime(s.created_at)}</span><span className="font-medium">{s.total_score} · {s.category}</span></div>
                ))}</div>
              </div>
            )}
          </div>

          <div className="card p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-semibold text-forest-950">Follow-ups</h2>
              <button className="btn-ghost text-xs" onClick={openFollowUp}><CalendarPlus size={14} /> Schedule</button>
            </div>
            {followUps.length === 0 ? <p className="text-sm text-slate-500">No follow-ups scheduled.</p> : (
              <ul className="space-y-2">{followUps.map((f) => (
                <li key={f.id} className="flex items-center gap-3 rounded-xl bg-slate-50 px-3 py-2">
                  <CalendarClock size={16} className={f.is_overdue ? 'text-red-500' : 'text-forest-600'} />
                  <div className="min-w-0 flex-1"><p className="truncate text-sm text-slate-800">{f.title}</p>
                    <p className={`text-xs ${f.is_overdue ? 'font-medium text-red-600' : 'text-slate-500'}`}>{f.status === 'pending' ? relativeDue(f.due_date) : `${f.status} · ${date(f.due_date)}`}</p></div>
                  <Pill>{f.type}</Pill>
                </li>
              ))}</ul>
            )}
          </div>

          <div className="card p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-semibold text-forest-950">Emails</h2>
              <div className="flex gap-1">
                <button className="btn-ghost text-xs" disabled={!lead.email || busy === 'email'} onClick={() => generateEmail('follow_up')}>
                  {busy === 'email' ? <Spinner size={14} /> : <Mail size={14} />} Generate
                </button>
              </div>
            </div>
            {!lead.email && <p className="text-xs text-amber-700">Add an email address to generate emails.</p>}
            {drafts.length === 0 ? <p className="text-sm text-slate-500">No emails yet.</p> : (
              <ul className="space-y-2">{drafts.map((d) => (
                <li key={d.id}><Link to={`/emails?draft=${d.id}`} className="flex items-center justify-between gap-2 rounded-xl bg-slate-50 px-3 py-2 hover:bg-forest-50">
                  <span className="truncate text-sm text-slate-800">{d.subject}</span><Pill className={d.status === 'sent' ? 'bg-emerald-50 text-emerald-700' : d.status === 'approved' ? 'bg-blue-50 text-blue-700' : d.status === 'rejected' ? 'bg-red-50 text-red-600' : 'bg-amber-50 text-amber-800'}>{label(d.status)}</Pill>
                </Link></li>
              ))}</ul>
            )}
          </div>
        </div>

        <div className="card p-5">
          <h2 className="mb-3 font-semibold text-forest-950">Interaction history</h2>
          <form onSubmit={addNote} className="mb-4 space-y-2 rounded-xl bg-slate-50 p-3">
            <div className="flex gap-2">
              <select className="input w-28" value={note.type} onChange={(e) => setNote({ ...note, type: e.target.value })} aria-label="Interaction type">
                {['note', 'call', 'email', 'meeting'].map((t) => <option key={t} value={t}>{label(t)}</option>)}
              </select>
              <input className="input" placeholder="Log a call, meeting or note…" value={note.summary} maxLength={4000} onChange={(e) => setNote({ ...note, summary: e.target.value })} />
            </div>
            <button className="btn-primary w-full" disabled={!note.summary.trim() || busy === 'note'}>Add to timeline</button>
          </form>
          <ol className="relative space-y-4 border-l border-slate-200 pl-5">
            {interactions.map((i) => (
              <li key={i.id} className="relative">
                <span className="absolute -left-[25px] top-1.5 h-2.5 w-2.5 rounded-full bg-emerald-500 ring-4 ring-white" />
                <div className="flex flex-wrap items-center gap-2"><Pill className={TYPE_STYLE[i.type]}>{label(i.type)}</Pill><span className="text-xs text-slate-400">{dateTime(i.created_at)}</span></div>
                <p className="mt-1 text-sm text-slate-700">{i.summary}</p>
                {i.user_name && <p className="text-xs text-slate-400">by {i.user_name}</p>}
              </li>
            ))}
          </ol>
        </div>
      </div>

      <Modal open={editOpen} onClose={() => setEditOpen(false)} title="Edit customer information" size="max-w-2xl"
        footer={<><button className="btn-secondary" onClick={() => setEditOpen(false)}>Cancel</button>
          <button className="btn-primary" onClick={saveEdit} disabled={busy === 'edit'}>{busy === 'edit' && <Spinner size={14} className="!text-white" />} Save changes</button></>}>
        {editForm && <LeadForm value={editForm} onChange={setEditForm} errors={editErrors} />}
        <p className="mt-3 text-xs text-slate-500">Tip: after changing requirement, budget or message, click “Re-qualify” to update the score.</p>
      </Modal>

      <Modal open={followOpen} onClose={() => setFollowOpen(false)} title="Schedule follow-up"
        footer={<><button className="btn-secondary" onClick={() => setFollowOpen(false)}>Cancel</button>
          <button className="btn-primary" onClick={saveFollowUp} disabled={!follow.title || busy === 'follow'}>Schedule</button></>}>
        <div className="space-y-3">
          <Field label="Title"><input className="input" value={follow.title} onChange={(e) => setFollow({ ...follow, title: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Type"><select className="input" value={follow.type} onChange={(e) => setFollow({ ...follow, type: e.target.value })}>
              {['call', 'email', 'meeting', 'task'].map((t) => <option key={t} value={t}>{label(t)}</option>)}</select></Field>
            <Field label="Due date" hint={follow.reason ? `AI suggestion: ${follow.reason}` : undefined}>
              <input className="input" type="date" value={follow.due_date} onChange={(e) => setFollow({ ...follow, due_date: e.target.value })} /></Field>
          </div>
          <Field label="Notes"><textarea className="input" value={follow.notes} onChange={(e) => setFollow({ ...follow, notes: e.target.value })} /></Field>
        </div>
      </Modal>

      <Modal open={!!statusChange} onClose={() => setStatusChange(null)} title={`Change status to “${statusChange?.status}”`}
        footer={<><button className="btn-secondary" onClick={() => setStatusChange(null)}>Cancel</button>
          <button className="btn-primary" onClick={changeStatus} disabled={busy === 'status'}>Update status</button></>}>
        <Field label="Note (optional)"><textarea className="input" value={statusChange?.note || ''} maxLength={1000}
          onChange={(e) => setStatusChange({ ...statusChange, note: e.target.value })} placeholder="Why is the status changing?" /></Field>
      </Modal>

      <ConfirmDialog open={confirmDelete} danger busy={busy === 'delete'} title="Delete this lead?" confirmLabel="Delete permanently"
        message={`${lead.name} and all related scores, interactions, follow-ups and emails will be permanently deleted.`}
        onCancel={() => setConfirmDelete(false)} onConfirm={doDelete} />
    </div>
  )
}
