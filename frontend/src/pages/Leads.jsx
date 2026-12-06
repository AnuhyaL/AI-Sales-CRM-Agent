import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { AlertTriangle, ArrowDownUp, ChevronLeft, ChevronRight, Download, Plus, Search, Trash2, Users, X } from 'lucide-react'
import api, { downloadFile, errorMessage } from '../api/client'
import LeadForm, { EMPTY_LEAD, toPayload, validateLead } from '../components/LeadForm'
import {
  CategoryBadge, ConfirmDialog, EmptyState, ErrorState, Modal, PageHeader, ScoreRing, Skeleton, Spinner, StatusBadge,
} from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { CATEGORIES, SOURCES, STATUSES, money, timeAgo } from '../lib/format'
import useFetch from '../lib/useFetch'

export function AddLeadModal({ open, onClose, onCreated }) {
  const toast = useToast()
  const [form, setForm] = useState({ ...EMPTY_LEAD, source: 'Manual' })
  const [runAi, setRunAi] = useState(true)
  const [errors, setErrors] = useState({})
  const [dups, setDups] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => { if (open) { setForm({ ...EMPTY_LEAD, source: 'Manual' }); setErrors({}); setDups(null) } }, [open])

  const submit = async (allowDuplicate = false) => {
    const errs = validateLead(form)
    setErrors(errs)
    if (Object.keys(errs).length) return
    setBusy(true)
    try {
      const res = await api.post('/api/leads', { ...toPayload(form), run_ai: runAi, allow_duplicate: allowDuplicate })
      const wf = res.data.workflow
      toast.success(wf ? `Lead created and scored ${wf.score?.total ?? 0}/100 (${wf.score?.category})` : 'Lead created')
      onCreated(res.data.lead)
    } catch (err) {
      if (err.response?.status === 409) setDups(err.response.data.detail.duplicates)
      else toast.error(errorMessage(err, 'Could not create lead'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Add new lead" size="max-w-2xl"
      footer={<>
        <button className="btn-secondary" onClick={onClose}>Cancel</button>
        {dups ? (
          <button className="btn-danger" onClick={() => submit(true)} disabled={busy}>{busy && <Spinner size={14} className="!text-white" />} Create anyway</button>
        ) : (
          <button className="btn-primary" onClick={() => submit(false)} disabled={busy}>{busy && <Spinner size={14} className="!text-white" />} {runAi ? 'Create & qualify with AI' : 'Create lead'}</button>
        )}
      </>}>
      {dups && (
        <div className="mb-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          <p className="flex items-center gap-2 font-medium"><AlertTriangle size={16} /> Possible duplicate — same email or phone exists:</p>
          <ul className="mt-2 space-y-1">
            {dups.map((d) => <li key={d.id}><Link className="font-medium underline" to={`/leads/${d.id}`} onClick={onClose}>{d.name}</Link> · {d.email || d.phone}</li>)}
          </ul>
        </div>
      )}
      <LeadForm value={form} onChange={(v) => { setForm(v); setDups(null) }} errors={errors} />
      <label className="mt-4 flex items-center gap-2 rounded-lg bg-forest-50 px-3 py-2.5 text-sm text-forest-900">
        <input type="checkbox" checked={runAi} onChange={(e) => setRunAi(e.target.checked)} className="accent-emerald-600" />
        Run the AI agent: extract intent, score the lead, schedule a follow-up and draft an email for approval
      </label>
    </Modal>
  )
}

export default function Leads() {
  const navigate = useNavigate()
  const toast = useToast()
  const { can } = useAuth()
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(params.get('q') || '')
  const [toDelete, setToDelete] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const filters = {
    q: params.get('q') || '', category: params.get('category') || '', status: params.get('status') || '',
    source: params.get('source') || '', location: params.get('location') || '',
    sort: params.get('sort') || 'created_at', order: params.get('order') || 'desc', page: Number(params.get('page') || 1),
  }
  const query = useMemo(() => {
    const p = new URLSearchParams()
    Object.entries(filters).forEach(([k, v]) => v && p.set(k, v))
    p.set('page_size', '15')
    return p.toString()
  }, [params]) // eslint-disable-line react-hooks/exhaustive-deps

  const { data, loading, error, reload } = useFetch(`/api/leads?${query}`)
  const { data: meta } = useFetch('/api/leads/meta')

  const update = (changes) => {
    const next = new URLSearchParams(params)
    Object.entries(changes).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)))
    if (!('page' in changes) && !('new' in changes)) next.delete('page')
    setParams(next)
  }

  useEffect(() => {
    const t = setTimeout(() => { if (search !== filters.q) update({ q: search }) }, 350)
    return () => clearTimeout(t)
  }, [search]) // eslint-disable-line react-hooks/exhaustive-deps

  const toggleSort = (col) => update({ sort: col, order: filters.sort === col && filters.order === 'desc' ? 'asc' : 'desc' })
  const activeFilters = ['category', 'status', 'source', 'location'].filter((f) => filters[f])
  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1

  const confirmDelete = async () => {
    setDeleting(true)
    try {
      await api.delete(`/api/leads/${toDelete.id}?confirm=true`)
      toast.success(`${toDelete.name} deleted`)
      setToDelete(null)
      reload(true)
    } catch (err) {
      toast.error(errorMessage(err, 'Delete failed'))
    } finally {
      setDeleting(false)
    }
  }

  const exportCsv = () => {
    const p = new URLSearchParams(query); p.delete('page'); p.delete('page_size')
    downloadFile(`/api/leads/export?${p}`, 'leads.csv').catch(() => toast.error('Export failed'))
  }

  const SortHead = ({ col, children, className = '' }) => (
    <th className={`th cursor-pointer select-none hover:text-slate-700 ${className}`} onClick={() => toggleSort(col)}>
      <span className="inline-flex items-center gap-1">{children}<ArrowDownUp size={12} className={filters.sort === col ? 'text-emerald-600' : 'opacity-40'} /></span>
    </th>
  )

  return (
    <div className="fade-in">
      <PageHeader title="Lead Management" subtitle={data ? `${data.total} leads in your CRM` : 'Manage and track every lead'}
        actions={<>
          <button className="btn-secondary" onClick={exportCsv}><Download size={16} /> Export</button>
          <button className="btn-primary" onClick={() => update({ new: '1' })}><Plus size={16} /> Add lead</button>
        </>} />

      <div className="card mb-4 p-3">
        <div className="flex flex-col gap-3 lg:flex-row">
          <div className="relative flex-1">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input className="input pl-9" placeholder="Search name, email, phone, company or requirement…" value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:flex">
            <select className="input lg:w-32" value={filters.category} onChange={(e) => update({ category: e.target.value })} aria-label="Category">
              <option value="">All categories</option>{CATEGORIES.map((c) => <option key={c}>{c}</option>)}
            </select>
            <select className="input lg:w-36" value={filters.status} onChange={(e) => update({ status: e.target.value })} aria-label="Status">
              <option value="">All statuses</option>{STATUSES.map((c) => <option key={c}>{c}</option>)}
            </select>
            <select className="input lg:w-36" value={filters.source} onChange={(e) => update({ source: e.target.value })} aria-label="Source">
              <option value="">All sources</option>{SOURCES.map((c) => <option key={c}>{c}</option>)}
            </select>
            <select className="input lg:w-36" value={filters.location} onChange={(e) => update({ location: e.target.value })} aria-label="Location">
              <option value="">All locations</option>{(meta?.locations || []).map((c) => <option key={c}>{c}</option>)}
            </select>
          </div>
        </div>
        {activeFilters.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {activeFilters.map((f) => (
              <button key={f} onClick={() => update({ [f]: '' })} className="inline-flex items-center gap-1 rounded-full bg-forest-50 px-2.5 py-1 text-xs font-medium text-forest-800 hover:bg-forest-100">
                {f}: {filters[f]} <X size={12} />
              </button>
            ))}
            <button className="text-xs text-slate-500 hover:underline" onClick={() => update({ category: '', status: '', source: '', location: '' })}>Clear all</button>
          </div>
        )}
      </div>

      {error ? <ErrorState message={error} onRetry={reload} /> : (
        <div className="card overflow-hidden">
          <div className="relative overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100">
              <thead className="bg-slate-50/70">
                <tr>
                  <SortHead col="name">Lead</SortHead>
                  <SortHead col="score">Score</SortHead>
                  <th className="th">Status</th>
                  <th className="th hidden md:table-cell">Service</th>
                  <th className="th hidden lg:table-cell">Location</th>
                  <SortHead col="budget" className="hidden md:table-cell">Budget</SortHead>
                  <th className="th hidden xl:table-cell">Source</th>
                  <SortHead col="created_at" className="hidden sm:table-cell">Created</SortHead>
                  <th className="th w-10"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading && Array.from({ length: 6 }).map((_, i) => (
                  <tr key={i}><td colSpan={9} className="px-4 py-3"><Skeleton className="h-8" /></td></tr>
                ))}
                {!loading && data?.items.map((l) => (
                  <tr key={l.id} className="cursor-pointer transition hover:bg-forest-50/40" onClick={() => navigate(`/leads/${l.id}`)}>
                    <td className="td">
                      <p className="font-medium text-slate-900">{l.name}</p>
                      <p className="text-xs text-slate-500">{l.company || l.email || l.phone}</p>
                    </td>
                    <td className="td"><div className="flex items-center gap-2"><ScoreRing score={l.score} size={38} /><CategoryBadge category={l.category} /></div></td>
                    <td className="td"><StatusBadge status={l.status} /></td>
                    <td className="td hidden md:table-cell">{l.service_category || <span className="text-slate-400">—</span>}</td>
                    <td className="td hidden lg:table-cell">{l.location || '—'}</td>
                    <td className="td hidden md:table-cell">{money(l.budget, true)}</td>
                    <td className="td hidden xl:table-cell">{l.source}</td>
                    <td className="td hidden whitespace-nowrap text-slate-500 sm:table-cell">{timeAgo(l.created_at)}</td>
                    <td className="td" onClick={(e) => e.stopPropagation()}>
                      {can('admin', 'manager') && (
                        <button className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600" onClick={() => setToDelete(l)} aria-label={`Delete ${l.name}`}>
                          <Trash2 size={16} />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!loading && data?.items.length === 0 && (
            <EmptyState icon={Users} title="No leads found" description={activeFilters.length || filters.q ? 'Try adjusting your search or filters.' : 'Add your first lead to get started.'}
              action={<button className="btn-primary" onClick={() => update({ new: '1' })}><Plus size={16} /> Add lead</button>} />
          )}
          {data && data.total > 0 && (
            <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-sm text-slate-500">
              <span>Page {data.page} of {totalPages} · {data.total} leads</span>
              <div className="flex gap-1">
                <button className="btn-secondary px-2" disabled={data.page <= 1} onClick={() => update({ page: String(data.page - 1) })} aria-label="Previous page"><ChevronLeft size={16} /></button>
                <button className="btn-secondary px-2" disabled={data.page >= totalPages} onClick={() => update({ page: String(data.page + 1) })} aria-label="Next page"><ChevronRight size={16} /></button>
              </div>
            </div>
          )}
        </div>
      )}

      <AddLeadModal open={params.get('new') === '1'} onClose={() => update({ new: '' })}
        onCreated={(lead) => navigate(`/leads/${lead.id}`)} />
      <ConfirmDialog open={!!toDelete} danger busy={deleting} title="Delete lead?" confirmLabel="Delete permanently"
        message={`This permanently deletes ${toDelete?.name} and all their scores, interactions, follow-ups and email drafts. This cannot be undone.`}
        onCancel={() => setToDelete(null)} onConfirm={confirmDelete} />
    </div>
  )
}
