import { useState } from 'react'
import { Field } from './ui'
import { SOURCES } from '../lib/format'

export const EMPTY_LEAD = { name: '', email: '', phone: '', company: '', location: '', requirement: '', budget: '', message: '', source: 'Website' }

export function validateLead(f, { requireEmail = false } = {}) {
  const e = {}
  if (!f.name || f.name.trim().length < 2) e.name = 'Name is required'
  if (requireEmail && !f.email) e.email = 'Email is required'
  if (f.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(f.email)) e.email = 'Enter a valid email'
  if (f.phone && !/^\+?[0-9 ()-]{7,20}$/.test(f.phone)) e.phone = 'Enter a valid phone number'
  if (!f.email && !f.phone) e.email = e.email || 'Provide an email or phone'
  if (f.budget !== '' && f.budget !== null && (isNaN(f.budget) || Number(f.budget) < 0)) e.budget = 'Budget must be a positive number'
  return e
}

export function toPayload(f) {
  const out = {}
  Object.entries(f).forEach(([k, v]) => {
    if (v === '' || v === null || v === undefined) return
    out[k] = k === 'budget' ? Number(v) : typeof v === 'string' ? v.trim() : v
  })
  return out
}

export default function LeadForm({ value, onChange, errors = {}, showSource = true, showCompany = true }) {
  const [touched, setTouched] = useState({})
  const set = (k) => (e) => onChange({ ...value, [k]: e.target.value })
  const blur = (k) => () => setTouched({ ...touched, [k]: true })
  const err = (k) => errors[k]
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Field label="Customer name *" error={err('name')}>
        <input className="input" value={value.name} onChange={set('name')} onBlur={blur('name')} maxLength={120} />
      </Field>
      {showCompany && (
        <Field label="Company">
          <input className="input" value={value.company} onChange={set('company')} maxLength={160} />
        </Field>
      )}
      <Field label="Email" error={err('email')}>
        <input className="input" type="email" value={value.email} onChange={set('email')} maxLength={255} />
      </Field>
      <Field label="Phone" error={err('phone')}>
        <input className="input" value={value.phone} onChange={set('phone')} placeholder="+1 (512) 555-0100" maxLength={32} />
      </Field>
      <Field label="Location">
        <input className="input" value={value.location} onChange={set('location')} placeholder="e.g. Austin" maxLength={120} />
      </Field>
      <Field label="Budget (USD)" error={err('budget')}>
        <input className="input" type="number" min="0" value={value.budget} onChange={set('budget')} placeholder="e.g. 30000" />
      </Field>
      <div className="sm:col-span-2">
        <Field label="Service / product requirement">
          <input className="input" value={value.requirement} onChange={set('requirement')} maxLength={2000}
            placeholder="e.g. E-commerce website with payment gateway" />
        </Field>
      </div>
      <div className="sm:col-span-2">
        <Field label="Message">
          <textarea className="input min-h-[96px]" value={value.message} onChange={set('message')} maxLength={5000}
            placeholder="Timeline, goals, anything else the customer shared…" />
        </Field>
      </div>
      {showSource && (
        <Field label="Lead source">
          <select className="input" value={value.source} onChange={set('source')}>
            {SOURCES.map((s) => <option key={s}>{s}</option>)}
          </select>
        </Field>
      )}
    </div>
  )
}
