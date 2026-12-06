import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, Sparkles } from 'lucide-react'
import api, { errorMessage } from '../api/client'
import LeadForm, { EMPTY_LEAD, toPayload, validateLead } from '../components/LeadForm'
import { Spinner } from '../components/ui'

export default function PublicInquiry() {
  const [form, setForm] = useState({ ...EMPTY_LEAD })
  const [honeypot, setHoneypot] = useState('')
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(null)
  const [serverError, setServerError] = useState('')

  const submit = async (e) => {
    e.preventDefault()
    const errs = validateLead(form, { requireEmail: true })
    setErrors(errs)
    if (Object.keys(errs).length) return
    setBusy(true)
    setServerError('')
    try {
      const res = await api.post('/api/public/inquiries', { ...toPayload(form), source: 'Website', website: honeypot })
      setDone(res.data.message)
    } catch (err) {
      setServerError(errorMessage(err, 'Could not submit your inquiry'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-b from-forest-50 to-white px-4 py-10">
      <div className="mx-auto max-w-2xl">
        <div className="mb-8 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-forest-800"><Sparkles className="text-emerald-300" size={20} /></div>
          <div>
            <p className="font-semibold text-forest-950">Verdant Tech Solutions</p>
            <p className="text-xs text-slate-500">Web · Mobile · CRM · Cloud · AI</p>
          </div>
        </div>
        <div className="card p-6 sm:p-8">
          {done ? (
            <div className="fade-in py-10 text-center">
              <CheckCircle2 className="mx-auto text-emerald-600" size={44} />
              <h1 className="mt-4 text-xl font-semibold text-forest-950">Inquiry received</h1>
              <p className="mt-2 text-slate-600">{done}</p>
              <button className="btn-secondary mt-6" onClick={() => { setDone(null); setForm({ ...EMPTY_LEAD }) }}>Submit another inquiry</button>
            </div>
          ) : (
            <form onSubmit={submit} noValidate>
              <h1 className="text-xl font-semibold text-forest-950">Tell us about your project</h1>
              <p className="mb-6 mt-1 text-sm text-slate-500">Our team typically responds within one business day.</p>
              <LeadForm value={form} onChange={setForm} errors={errors} showSource={false} />
              {/* Honeypot: hidden from humans, bots fill it */}
              <input type="text" name="website" tabIndex={-1} autoComplete="off" value={honeypot} onChange={(e) => setHoneypot(e.target.value)}
                className="absolute -left-[9999px] h-0 w-0 opacity-0" aria-hidden="true" />
              {serverError && <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{serverError}</p>}
              <button className="btn-primary mt-6 w-full py-2.5" disabled={busy}>{busy && <Spinner size={16} className="!text-white" />} Submit inquiry</button>
            </form>
          )}
        </div>
        <p className="mt-6 text-center text-xs text-slate-400">Sales team? <Link to="/login" className="text-emerald-700 hover:underline">Sign in</Link></p>
      </div>
    </div>
  )
}
