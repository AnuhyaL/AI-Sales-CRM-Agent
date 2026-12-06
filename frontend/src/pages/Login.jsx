import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { BarChart3, Bot, Sparkles, Target } from 'lucide-react'
import { errorMessage } from '../api/client'
import { Spinner } from '../components/ui'
import { useAuth } from '../context/AuthContext'

const DEMO = [
  { role: 'Admin', email: 'admin@verdanttech.example', password: 'Admin@123' },
  { role: 'Manager', email: 'manager@verdanttech.example', password: 'Manager@123' },
  { role: 'Sales', email: 'sales@verdanttech.example', password: 'Sales@123' },
]

export default function Login() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ email: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to="/" replace />

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await login(form.email, form.password)
      navigate('/')
    } catch (err) {
      setError(errorMessage(err, 'Login failed'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="relative hidden overflow-hidden bg-forest-900 p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="absolute -right-24 -top-24 h-96 w-96 rounded-full bg-emerald-500/10 blur-3xl" />
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-500/15 ring-1 ring-emerald-400/30">
            <Sparkles className="text-emerald-300" size={20} />
          </div>
          <span className="text-lg font-semibold">AI Sales &amp; CRM Agent</span>
        </div>
        <div className="relative max-w-md">
          <h2 className="text-4xl font-semibold leading-tight">Qualify every lead in seconds — transparently.</h2>
          <p className="mt-4 text-forest-200">LangGraph agents extract intent, score leads with auditable rules, draft follow-ups and answer from your company knowledge.</p>
          <div className="mt-10 grid gap-4">
            {[[Target, 'Rule-based 0–100 scoring with explanations'], [Bot, 'CRM assistant connected to live data'], [BarChart3, 'Real-time pipeline analytics']].map(([Icon, t]) => (
              <div key={t} className="flex items-center gap-3 text-sm text-forest-100"><Icon size={18} className="text-emerald-300" /> {t}</div>
            ))}
          </div>
        </div>
        <p className="text-xs text-forest-300">Verdant Tech Solutions · Sales workspace</p>
      </div>

      <div className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <h1 className="text-2xl font-semibold text-forest-950">Welcome back</h1>
          <p className="mt-1 text-sm text-slate-500">Sign in to your sales workspace</p>
          <form onSubmit={submit} className="mt-8 space-y-4">
            <label className="block">
              <span className="label">Email</span>
              <input className="input" type="email" autoComplete="email" required value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })} />
            </label>
            <label className="block">
              <span className="label">Password</span>
              <input className="input" type="password" autoComplete="current-password" required value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })} />
            </label>
            {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
            <button className="btn-primary w-full py-2.5" disabled={busy}>{busy && <Spinner size={16} className="!text-white" />} Sign in</button>
          </form>
          <div className="mt-8 rounded-xl border border-dashed border-slate-200 p-4">
            <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">Demo accounts</p>
            <div className="space-y-1">
              {DEMO.map((d) => (
                <button key={d.role} type="button" onClick={() => setForm({ email: d.email, password: d.password })}
                  className="flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left text-sm hover:bg-forest-50">
                  <span className="font-medium text-forest-800">{d.role}</span>
                  <span className="truncate pl-2 text-xs text-slate-500">{d.email}</span>
                </button>
              ))}
            </div>
          </div>
          <p className="mt-6 text-center text-sm text-slate-500">
            Customer? <Link to="/inquiry" className="font-medium text-emerald-700 hover:underline">Submit an inquiry</Link>
          </p>
        </div>
      </div>
    </div>
  )
}
