import { useEffect, useState } from 'react'
import { Cpu, Database, KeyRound, Mail, Plus, Save, ShieldCheck, Trash2, Zap } from 'lucide-react'
import api, { errorMessage } from '../api/client'
import { ErrorState, Field, Modal, PageHeader, PageLoader, Pill, Spinner, Tabs } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { date } from '../lib/format'
import useFetch from '../lib/useFetch'

function Profile() {
  const { user } = useAuth()
  const toast = useToast()
  const [pw, setPw] = useState({ current_password: '', new_password: '', confirm: '' })
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    if (pw.new_password.length < 8) return toast.error('New password must be at least 8 characters')
    if (pw.new_password !== pw.confirm) return toast.error('Passwords do not match')
    setBusy(true)
    try {
      await api.post('/api/auth/change-password', { current_password: pw.current_password, new_password: pw.new_password })
      toast.success('Password updated')
      setPw({ current_password: '', new_password: '', confirm: '' })
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div className="card p-5">
        <h2 className="mb-4 font-semibold text-forest-950">Your profile</h2>
        <dl className="space-y-3 text-sm">
          <div><dt className="text-xs text-slate-500">Name</dt><dd className="text-slate-800">{user.full_name}</dd></div>
          <div><dt className="text-xs text-slate-500">Email</dt><dd className="text-slate-800">{user.email}</dd></div>
          <div><dt className="text-xs text-slate-500">Role</dt><dd><Pill className="bg-forest-50 capitalize text-forest-800">{user.role}</Pill></dd></div>
          <div><dt className="text-xs text-slate-500">Member since</dt><dd className="text-slate-800">{date(user.created_at)}</dd></div>
        </dl>
      </div>
      <form onSubmit={submit} className="card space-y-3 p-5">
        <h2 className="flex items-center gap-2 font-semibold text-forest-950"><KeyRound size={16} /> Change password</h2>
        <Field label="Current password"><input className="input" type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
        <Field label="New password" hint="At least 8 characters"><input className="input" type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
        <Field label="Confirm new password"><input className="input" type="password" autoComplete="new-password" value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} /></Field>
        <button className="btn-primary" disabled={busy || !pw.current_password}>{busy && <Spinner size={14} className="!text-white" />} Update password</button>
      </form>
    </div>
  )
}

function Company({ editable }) {
  const toast = useToast()
  const { data, loading, error, reload } = useFetch('/api/settings/company')
  const [cfg, setCfg] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (data) setCfg({ ...data, areasText: data.service_areas.join(', '), services: data.services.map((s) => ({ ...s, kw: s.keywords.join(', ') })) }) }, [data])
  if (loading || !cfg) return error ? <ErrorState message={error} onRetry={reload} /> : <PageLoader />

  const setSvc = (i, k, v) => setCfg({ ...cfg, services: cfg.services.map((s, j) => (j === i ? { ...s, [k]: v } : s)) })
  const save = async () => {
    setBusy(true)
    try {
      await api.put('/api/settings/company', {
        company_name: cfg.company_name, currency: cfg.currency, auto_generate_followups: cfg.auto_generate_followups,
        service_areas: cfg.areasText.split(',').map((a) => a.trim()).filter(Boolean),
        services: cfg.services.filter((s) => s.name.trim()).map((s) => ({ name: s.name.trim(), min_budget: Number(s.min_budget) || 0, keywords: s.kw.split(',').map((k) => k.trim()).filter(Boolean) })),
      })
      toast.success('Company configuration saved — new scores will use these rules')
      reload(true)
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="card p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-semibold text-forest-950">Scoring configuration</h2>
          <p className="text-xs text-slate-500">Services and minimum budgets drive “Budget suitability” and “Service fit”; service areas drive “Location fit”.</p>
        </div>
        {editable ? <button className="btn-primary" onClick={save} disabled={busy}>{busy ? <Spinner size={14} className="!text-white" /> : <Save size={16} />} Save</button> : <Pill>Read-only (admin only)</Pill>}
      </div>
      <fieldset disabled={!editable} className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Company name"><input className="input" value={cfg.company_name} onChange={(e) => setCfg({ ...cfg, company_name: e.target.value })} /></Field>
          <Field label="Currency"><input className="input" value={cfg.currency} maxLength={8} onChange={(e) => setCfg({ ...cfg, currency: e.target.value })} /></Field>
          <label className="mt-5 flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" className="accent-emerald-600" checked={cfg.auto_generate_followups} onChange={(e) => setCfg({ ...cfg, auto_generate_followups: e.target.checked })} /> Auto-create follow-ups &amp; email drafts</label>
        </div>
        <Field label="Service areas (comma separated)"><input className="input" value={cfg.areasText} onChange={(e) => setCfg({ ...cfg, areasText: e.target.value })} /></Field>
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead><tr><th className="th px-2">Service</th><th className="th px-2">Min budget</th><th className="th px-2">Keywords (comma separated)</th><th /></tr></thead>
            <tbody>{cfg.services.map((s, i) => (
              <tr key={i}>
                <td className="p-1.5"><input className="input min-w-[160px]" value={s.name} onChange={(e) => setSvc(i, 'name', e.target.value)} /></td>
                <td className="p-1.5"><input className="input w-32" type="number" min="0" value={s.min_budget} onChange={(e) => setSvc(i, 'min_budget', e.target.value)} /></td>
                <td className="p-1.5"><input className="input min-w-[260px]" value={s.kw} onChange={(e) => setSvc(i, 'kw', e.target.value)} /></td>
                <td className="p-1.5">{editable && <button type="button" className="rounded p-1.5 text-slate-400 hover:text-red-600" onClick={() => setCfg({ ...cfg, services: cfg.services.filter((_, j) => j !== i) })} aria-label="Remove service"><Trash2 size={15} /></button>}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        {editable && <button type="button" className="btn-secondary" onClick={() => setCfg({ ...cfg, services: [...cfg.services, { name: '', min_budget: 0, kw: '' }] })}><Plus size={16} /> Add service</button>}
      </fieldset>
    </div>
  )
}

function Team() {
  const toast = useToast()
  const { user: me } = useAuth()
  const { data, loading, error, reload } = useFetch('/api/users')
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({ full_name: '', email: '', password: '', role: 'sales' })
  const update = async (u, changes) => {
    try { await api.patch(`/api/users/${u.id}`, changes); toast.success('User updated'); reload(true) } catch (err) { toast.error(errorMessage(err)) }
  }
  const create = async () => {
    try { await api.post('/api/users', form); toast.success('User created'); setOpen(false); reload(true) } catch (err) { toast.error(errorMessage(err)) }
  }
  if (error) return <ErrorState message={error} onRetry={reload} />
  return (
    <div className="card overflow-hidden">
      <div className="flex items-center justify-between p-5">
        <h2 className="font-semibold text-forest-950">Team members</h2>
        <button className="btn-primary" onClick={() => { setForm({ full_name: '', email: '', password: '', role: 'sales' }); setOpen(true) }}><Plus size={16} /> Add user</button>
      </div>
      {loading ? <PageLoader /> : (
        <div className="overflow-x-auto"><table className="min-w-full divide-y divide-slate-100">
          <thead className="bg-slate-50/70"><tr><th className="th">Name</th><th className="th">Email</th><th className="th">Role</th><th className="th">Status</th></tr></thead>
          <tbody className="divide-y divide-slate-100">{data.map((u) => (
            <tr key={u.id}>
              <td className="td font-medium">{u.full_name}</td><td className="td">{u.email}</td>
              <td className="td"><select className="input w-32" value={u.role} disabled={u.id === me.id} onChange={(e) => update(u, { role: e.target.value })}>{['admin', 'manager', 'sales'].map((r) => <option key={r}>{r}</option>)}</select></td>
              <td className="td"><button disabled={u.id === me.id} onClick={() => update(u, { is_active: !u.is_active })} className={`rounded-full px-2.5 py-1 text-xs font-medium ${u.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500'}`}>{u.is_active ? 'Active' : 'Disabled'}</button></td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="Add team member" footer={<><button className="btn-secondary" onClick={() => setOpen(false)}>Cancel</button><button className="btn-primary" onClick={create}>Create user</button></>}>
        <div className="space-y-3">
          <Field label="Full name"><input className="input" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></Field>
          <Field label="Email"><input className="input" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
          <Field label="Temporary password" hint="At least 8 characters"><input className="input" type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
          <Field label="Role"><select className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}><option value="sales">Sales — manage own &amp; unassigned leads</option><option value="manager">Manager — delete leads, manage knowledge base</option><option value="admin">Admin — full access</option></select></Field>
        </div>
      </Modal>
    </div>
  )
}

function System() {
  const { data, loading, error, reload } = useFetch('/api/settings/system')
  if (loading) return <PageLoader />
  if (error) return <ErrorState message={error} onRetry={reload} />
  const rows = [
    [Cpu, 'LLM provider', `${data.llm.provider}${data.llm.model ? ` · ${data.llm.model}` : ''}`, data.llm.enabled ? 'Connected' : 'Fallback mode', data.llm.enabled],
    [Zap, 'Embeddings (RAG)', `${data.embeddings.provider} · ${data.embeddings.model}`, 'Active', true],
    [Database, 'Database', data.database, 'Connected', true],
    [Mail, 'Email delivery', data.email_delivery, data.email_delivery === 'smtp' ? 'SMTP' : 'Simulated', data.email_delivery === 'smtp'],
    [ShieldCheck, 'AI rate limit', data.rate_limit, 'Enforced', true],
  ]
  return (
    <div className="card divide-y divide-slate-100">
      {rows.map(([Icon, name, value, state, ok]) => (
        <div key={name} className="flex items-center gap-4 p-4">
          <div className="rounded-lg bg-forest-50 p-2 text-forest-700"><Icon size={18} /></div>
          <div className="flex-1"><p className="text-sm font-medium text-slate-800">{name}</p><p className="text-xs text-slate-500">{value}</p></div>
          <Pill className={ok ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-800'}>{state}</Pill>
        </div>
      ))}
      {!data.llm.enabled && <p className="p-4 text-xs text-slate-500">No LLM key configured: extraction uses heuristics, emails use templates and the assistant uses a rule-based router. Set <code className="rounded bg-slate-100 px-1">ANTHROPIC_API_KEY</code> (or another provider's key) in <code className="rounded bg-slate-100 px-1">backend/.env</code> and restart to enable the LLM. API keys stay on the server and are never sent to the browser.</p>}
    </div>
  )
}

export default function Settings() {
  const { can } = useAuth()
  const [tab, setTab] = useState('profile')
  const tabs = [{ value: 'profile', label: 'Profile' }, { value: 'company', label: 'Company & scoring' }, ...(can('admin') ? [{ value: 'team', label: 'Team' }] : []), { value: 'system', label: 'AI & system' }]
  return (
    <div className="fade-in">
      <PageHeader title="Settings" subtitle="Manage your account, scoring rules, team and AI configuration." />
      <div className="mb-6"><Tabs tabs={tabs} value={tab} onChange={setTab} /></div>
      {tab === 'profile' && <Profile />}
      {tab === 'company' && <Company editable={can('admin')} />}
      {tab === 'team' && <Team />}
      {tab === 'system' && <System />}
    </div>
  )
}
