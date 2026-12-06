import { useEffect, useState } from 'react'
import api from '../api/client'

/** Searchable lead selector. */
export default function LeadPicker({ value, onChange }) {
  const [q, setQ] = useState('')
  const [options, setOptions] = useState([])
  useEffect(() => {
    const t = setTimeout(() => {
      api.get(`/api/leads?page_size=20&sort=score&q=${encodeURIComponent(q)}`).then((r) => setOptions(r.data.items)).catch(() => {})
    }, 250)
    return () => clearTimeout(t)
  }, [q])
  return (
    <div className="space-y-2">
      <input className="input" placeholder="Search leads…" value={q} onChange={(e) => setQ(e.target.value)} />
      <select className="input" size={5} value={value || ''} onChange={(e) => onChange(Number(e.target.value), options.find((o) => o.id === Number(e.target.value)))}>
        {options.map((o) => <option key={o.id} value={o.id}>{o.name} — {o.category || 'Unscored'} {o.score ?? ''} · {o.status}</option>)}
      </select>
    </div>
  )
}
