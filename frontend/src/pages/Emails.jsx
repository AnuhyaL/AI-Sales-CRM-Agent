import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { CheckCircle2, Mail, Save, Send, ShieldCheck, Sparkles, Trash2, XCircle } from 'lucide-react'
import api, { errorMessage } from '../api/client'
import LeadPicker from '../components/LeadPicker'
import { ConfirmDialog, EmptyState, ErrorState, Field, Modal, PageHeader, Pill, Skeleton, Spinner, Tabs } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { dateTime, label, timeAgo } from '../lib/format'
import useFetch from '../lib/useFetch'

const STATUS_STYLE = {
  pending_approval: 'bg-amber-50 text-amber-800', approved: 'bg-blue-50 text-blue-700', sent: 'bg-emerald-50 text-emerald-700', rejected: 'bg-red-50 text-red-600',
}

export default function Emails() {
  const toast = useToast()
  const [params, setParams] = useSearchParams()
  const [status, setStatus] = useState(params.get('draft') ? '' : 'pending_approval')
  const { data, loading, error, reload } = useFetch(`/api/emails${status ? `?status=${status}` : ''}`)
  const selectedId = Number(params.get('draft')) || null
  const selected = data?.find((d) => d.id === selectedId)
  const [edit, setEdit] = useState(null)
  const [busy, setBusy] = useState('')
  const [confirm, setConfirm] = useState(null)
  const [genOpen, setGenOpen] = useState(false)
  const [gen, setGen] = useState({ lead_id: null, purpose: 'follow_up', instructions: '' })

  useEffect(() => { setEdit(selected ? { subject: selected.subject, body: selected.body } : null) }, [selected?.id, selected?.updated_at]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (!selectedId && data?.length) setParams({ draft: String(data[0].id) }, { replace: true }) }, [data]) // eslint-disable-line react-hooks/exhaustive-deps

  const dirty = selected && edit && (edit.subject !== selected.subject || edit.body !== selected.body)

  const call = async (key, fn, msg) => {
    setBusy(key)
    try {
      const r = await fn()
      toast.success(msg)
      await reload(true)
      return r
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy('')
      setConfirm(null)
    }
  }

  const save = () => call('save', () => api.patch(`/api/emails/${selected.id}`, edit), 'Draft saved — approval required again')
  const approve = () => call('approve', () => api.post(`/api/emails/${selected.id}/approve`), 'Email approved')
  const reject = () => call('reject', () => api.post(`/api/emails/${selected.id}/reject`), 'Draft rejected')
  const send = () => call('send', () => api.post(`/api/emails/${selected.id}/send`, { confirm: true }), `Email sent to ${selected.lead_email}`)
  const remove = () => call('delete', () => api.delete(`/api/emails/${selected.id}?confirm=true`), 'Draft deleted').then(() => setParams({}))

  const generate = async () => {
    if (!gen.lead_id) return toast.error('Choose a lead')
    setBusy('gen')
    try {
      const r = await api.post('/api/emails/generate', { ...gen, instructions: gen.instructions || null })
      toast.success(`Draft generated (${r.data.generated_by === 'llm' ? 'AI' : 'template'})`)
      setGenOpen(false)
      setStatus('pending_approval')
      setParams({ draft: String(r.data.id) })
      reload(true)
    } catch (err) {
      toast.error(errorMessage(err, 'Email generation failed'))
    } finally {
      setBusy('')
    }
  }

  return (
    <div className="fade-in">
      <PageHeader title="Email Automation" subtitle="AI drafts personalised follow-ups. Nothing is sent until a salesperson approves and confirms."
        actions={<button className="btn-primary" onClick={() => { setGen({ lead_id: null, purpose: 'follow_up', instructions: '' }); setGenOpen(true) }}><Sparkles size={16} /> Generate email</button>} />

      <div className="mb-4">
        <Tabs value={status} onChange={(v) => { setStatus(v); setParams({}) }} tabs={[
          { value: 'pending_approval', label: 'Awaiting approval' }, { value: 'approved', label: 'Approved' },
          { value: 'sent', label: 'Sent' }, { value: 'rejected', label: 'Rejected' }, { value: '', label: 'All' },
        ]} />
      </div>

      {error ? <ErrorState message={error} onRetry={reload} /> : (
        <div className="grid gap-6 lg:grid-cols-5">
          <div className="card max-h-[70vh] divide-y divide-slate-100 overflow-y-auto lg:col-span-2">
            {loading && Array.from({ length: 4 }).map((_, i) => <div key={i} className="p-4"><Skeleton className="h-12" /></div>)}
            {!loading && data?.length === 0 && <EmptyState icon={Mail} title="No emails here" description="Generate an email or let the AI agent draft one when new leads arrive." />}
            {!loading && data?.map((d) => (
              <button key={d.id} onClick={() => setParams({ draft: String(d.id) })}
                className={`block w-full p-4 text-left transition ${d.id === selectedId ? 'bg-forest-50' : 'hover:bg-slate-50'}`}>
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-medium text-slate-800">{d.lead_name}</span>
                  <span className="shrink-0 text-xs text-slate-400">{timeAgo(d.created_at)}</span>
                </div>
                <p className="truncate text-sm text-slate-600">{d.subject}</p>
                <div className="mt-1.5 flex gap-1.5"><Pill className={STATUS_STYLE[d.status]}>{label(d.status)}</Pill><Pill>{label(d.purpose)}</Pill></div>
              </button>
            ))}
          </div>

          <div className="card p-5 lg:col-span-3">
            {!selected ? <EmptyState icon={Mail} title="Select an email" description="Choose a draft to review, edit and approve." /> : (
              <div className="fade-in">
                <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-sm text-slate-500">To: <Link to={`/leads/${selected.lead_id}`} className="font-medium text-emerald-700 hover:underline">{selected.lead_name}</Link> &lt;{selected.lead_email || 'no email'}&gt;</p>
                    <p className="text-xs text-slate-400">Created {dateTime(selected.created_at)} · {selected.generated_by === 'llm' ? 'AI-generated' : 'Template'}{selected.sent_at && ` · Sent ${dateTime(selected.sent_at)}`}</p>
                  </div>
                  <Pill className={STATUS_STYLE[selected.status]}>{label(selected.status)}</Pill>
                </div>
                {edit && (
                  <div className="space-y-3">
                    <Field label="Subject"><input className="input" value={edit.subject} disabled={selected.status === 'sent'} onChange={(e) => setEdit({ ...edit, subject: e.target.value })} /></Field>
                    <Field label="Body"><textarea className="input min-h-[280px] font-[inherit] leading-relaxed" value={edit.body} disabled={selected.status === 'sent'} onChange={(e) => setEdit({ ...edit, body: e.target.value })} /></Field>
                  </div>
                )}
                {selected.status !== 'sent' && (
                  <div className="mt-4 flex flex-wrap items-center gap-2">
                    {dirty && <button className="btn-secondary" onClick={save} disabled={busy === 'save'}><Save size={16} /> Save edits</button>}
                    {selected.status === 'pending_approval' && !dirty && <button className="btn-accent" onClick={approve} disabled={!!busy}>{busy === 'approve' ? <Spinner size={16} className="!text-white" /> : <CheckCircle2 size={16} />} Approve</button>}
                    {selected.status === 'approved' && !dirty && <button className="btn-primary" onClick={() => setConfirm('send')} disabled={!!busy || !selected.lead_email}><Send size={16} /> Send email</button>}
                    {selected.status !== 'rejected' && <button className="btn-secondary" onClick={reject} disabled={!!busy}><XCircle size={16} /> Reject</button>}
                    <button className="btn-ghost ml-auto text-slate-400 hover:text-red-600" onClick={() => setConfirm('delete')} aria-label="Delete draft"><Trash2 size={16} /></button>
                  </div>
                )}
                <p className="mt-4 flex items-center gap-1.5 text-xs text-slate-500"><ShieldCheck size={14} className="text-emerald-600" /> Workflow: AI draft → salesperson review/edit → approve → confirm send. Edits reset approval.</p>
              </div>
            )}
          </div>
        </div>
      )}

      <Modal open={genOpen} onClose={() => setGenOpen(false)} title="Generate personalised email"
        footer={<><button className="btn-secondary" onClick={() => setGenOpen(false)}>Cancel</button>
          <button className="btn-primary" onClick={generate} disabled={busy === 'gen'}>{busy === 'gen' ? <Spinner size={14} className="!text-white" /> : <Sparkles size={14} />} Generate draft</button></>}>
        <div className="space-y-3">
          <Field label="Lead"><LeadPicker value={gen.lead_id} onChange={(id) => setGen({ ...gen, lead_id: id })} /></Field>
          <Field label="Purpose"><select className="input" value={gen.purpose} onChange={(e) => setGen({ ...gen, purpose: e.target.value })}>
            <option value="follow_up">Follow-up</option><option value="info_request">Request missing information</option><option value="proposal">Proposal / meeting request</option></select></Field>
          <Field label="Extra instructions (optional)" hint="e.g. mention our Austin office, keep it brief">
            <textarea className="input" value={gen.instructions} maxLength={1000} onChange={(e) => setGen({ ...gen, instructions: e.target.value })} /></Field>
        </div>
      </Modal>

      <ConfirmDialog open={confirm === 'send'} busy={busy === 'send'} title="Send this email?" confirmLabel="Yes, send email"
        message={`This will send “${selected?.subject}” to ${selected?.lead_email}. External emails cannot be recalled.`}
        onCancel={() => setConfirm(null)} onConfirm={send} />
      <ConfirmDialog open={confirm === 'delete'} danger busy={busy === 'delete'} title="Delete draft?" confirmLabel="Delete"
        message="This draft will be permanently deleted." onCancel={() => setConfirm(null)} onConfirm={remove} />
    </div>
  )
}
