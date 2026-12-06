import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AlarmClock, CalendarCheck, CalendarClock, CalendarDays, Check, ListTodo, Plus, Trash2 } from 'lucide-react'
import api, { errorMessage } from '../api/client'
import LeadPicker from '../components/LeadPicker'
import {
  CategoryBadge, ConfirmDialog, EmptyState, ErrorState, Field, Modal, PageHeader, Pill, Skeleton, Spinner, StatCard, Tabs,
} from '../components/ui'
import { useToast } from '../context/ToastContext'
import { date, label, relativeDue } from '../lib/format'
import useFetch from '../lib/useFetch'

const EMPTY = { lead_id: null, title: '', type: 'call', due_date: '', notes: '' }

export default function FollowUps() {
  const toast = useToast()
  const [view, setView] = useState('upcoming')
  const { data, loading, error, reload } = useFetch(`/api/follow-ups?view=${view}`)
  const summary = useFetch('/api/follow-ups/summary')
  const [modal, setModal] = useState(false)
  const [form, setForm] = useState(EMPTY)
  const [suggestion, setSuggestion] = useState('')
  const [busyId, setBusyId] = useState(null)
  const [toDelete, setToDelete] = useState(null)
  const [reschedule, setReschedule] = useState(null)

  const refresh = () => { reload(true); summary.reload(true) }

  const patch = async (task, changes, msg) => {
    setBusyId(task.id)
    try {
      await api.patch(`/api/follow-ups/${task.id}`, changes)
      toast.success(msg)
      refresh()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusyId(null)
    }
  }

  const pickLead = async (id, lead) => {
    setForm((f) => ({ ...f, lead_id: id, title: f.title || `Follow up with ${lead?.name?.split(' ')[0] || 'lead'}` }))
    try {
      const r = await api.get(`/api/follow-ups/suggest-date?lead_id=${id}`)
      setForm((f) => ({ ...f, due_date: r.data.due_date }))
      setSuggestion(r.data.reason)
    } catch { /* suggestion optional */ }
  }

  const create = async () => {
    if (!form.lead_id || form.title.trim().length < 2) return toast.error('Choose a lead and enter a title')
    try {
      await api.post('/api/follow-ups', { ...form, due_date: form.due_date || null })
      toast.success('Follow-up scheduled')
      setModal(false)
      refresh()
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  const doDelete = async () => {
    try {
      await api.delete(`/api/follow-ups/${toDelete.id}?confirm=true`)
      toast.success('Follow-up deleted')
      setToDelete(null)
      refresh()
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  const s = summary.data
  return (
    <div className="fade-in">
      <PageHeader title="Follow-up Management" subtitle="AI-suggested follow-up dates: Hot leads next business day, Warm within 3 days, Cold within a week."
        actions={<button className="btn-primary" onClick={() => { setForm(EMPTY); setSuggestion(''); setModal(true) }}><Plus size={16} /> New follow-up</button>} />

      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Overdue" value={s?.overdue ?? '—'} icon={AlarmClock} tone="red" />
        <StatCard label="Due today" value={s?.today ?? '—'} icon={CalendarClock} tone="amber" />
        <StatCard label="Next 7 days" value={s?.this_week ?? '—'} icon={CalendarDays} tone="emerald" />
        <StatCard label="All pending" value={s?.pending ?? '—'} icon={ListTodo} />
      </div>

      <div className="mb-4">
        <Tabs value={view} onChange={setView} tabs={[
          { value: 'overdue', label: 'Overdue', count: s?.overdue }, { value: 'today', label: 'Today', count: s?.today },
          { value: 'upcoming', label: 'Upcoming' }, { value: 'completed', label: 'Completed' }, { value: 'all', label: 'All' },
        ]} />
      </div>

      {error ? <ErrorState message={error} onRetry={reload} /> : (
        <div className="card divide-y divide-slate-100">
          {loading && Array.from({ length: 4 }).map((_, i) => <div key={i} className="p-4"><Skeleton className="h-10" /></div>)}
          {!loading && data?.length === 0 && <EmptyState icon={CalendarCheck} title={view === 'overdue' ? 'Nothing overdue 🎉' : 'No follow-ups here'} description="Follow-ups are created automatically by the AI agent and can be added manually." />}
          {!loading && data?.map((t) => (
            <div key={t.id} className={`flex flex-col gap-3 p-4 sm:flex-row sm:items-center ${t.is_overdue ? 'bg-red-50/40' : ''}`}>
              <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${t.status === 'completed' ? 'bg-emerald-50 text-emerald-600' : t.is_overdue ? 'bg-red-100 text-red-600' : 'bg-forest-50 text-forest-700'}`}>
                {t.status === 'completed' ? <Check size={18} /> : <CalendarClock size={18} />}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <p className={`font-medium ${t.status === 'completed' ? 'text-slate-500 line-through' : 'text-slate-800'}`}>{t.title}</p>
                  <Pill>{label(t.type)}</Pill>
                  {t.is_overdue && <Pill className="bg-red-100 text-red-700">Overdue</Pill>}
                </div>
                <p className="mt-0.5 text-sm text-slate-500">
                  <Link to={`/leads/${t.lead_id}`} className="font-medium text-emerald-700 hover:underline">{t.lead_name}</Link>
                  {' · '}{t.status === 'pending' ? `${relativeDue(t.due_date)} (${date(t.due_date)})` : `${label(t.status)} ${date(t.completed_at)}`}
                </p>
                {t.notes && <p className="mt-1 text-xs text-slate-500">{t.notes}</p>}
              </div>
              <CategoryBadge category={t.lead_category} />
              {t.status === 'pending' && (
                <div className="flex gap-2">
                  <button className="btn-accent px-3 py-1.5 text-xs" disabled={busyId === t.id} onClick={() => patch(t, { status: 'completed' }, 'Marked as done — logged to interaction history')}>
                    {busyId === t.id ? <Spinner size={14} className="!text-white" /> : <Check size={14} />} Done
                  </button>
                  <button className="btn-secondary px-3 py-1.5 text-xs" onClick={() => setReschedule({ task: t, due_date: t.due_date })}>Reschedule</button>
                  <button className="btn-ghost p-1.5 text-slate-400 hover:text-red-600" onClick={() => setToDelete(t)} aria-label="Delete follow-up"><Trash2 size={16} /></button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <Modal open={modal} onClose={() => setModal(false)} title="New follow-up task"
        footer={<><button className="btn-secondary" onClick={() => setModal(false)}>Cancel</button><button className="btn-primary" onClick={create}>Create task</button></>}>
        <div className="space-y-3">
          <Field label="Lead"><LeadPicker value={form.lead_id} onChange={pickLead} /></Field>
          <Field label="Title"><input className="input" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} maxLength={200} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Type"><select className="input" value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })}>
              {['call', 'email', 'meeting', 'task'].map((t) => <option key={t} value={t}>{label(t)}</option>)}</select></Field>
            <Field label="Due date" hint={suggestion && `Suggested: ${suggestion}`}><input className="input" type="date" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} /></Field>
          </div>
          <Field label="Notes"><textarea className="input" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} maxLength={2000} /></Field>
        </div>
      </Modal>

      <Modal open={!!reschedule} onClose={() => setReschedule(null)} title="Reschedule follow-up"
        footer={<><button className="btn-secondary" onClick={() => setReschedule(null)}>Cancel</button>
          <button className="btn-primary" onClick={() => { patch(reschedule.task, { due_date: reschedule.due_date }, 'Follow-up rescheduled'); setReschedule(null) }}>Save</button></>}>
        <Field label="New due date"><input className="input" type="date" value={reschedule?.due_date || ''} onChange={(e) => setReschedule({ ...reschedule, due_date: e.target.value })} /></Field>
      </Modal>

      <ConfirmDialog open={!!toDelete} danger title="Delete follow-up?" confirmLabel="Delete" message={`Delete “${toDelete?.title}”? This cannot be undone.`}
        onCancel={() => setToDelete(null)} onConfirm={doDelete} />
    </div>
  )
}
