import { Fragment, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Bot, Mail, RotateCcw, Send, ShieldCheck, Sparkles, User, X } from 'lucide-react'
import api, { errorMessage } from '../api/client'
import { CategoryBadge, PageHeader, Pill, Spinner, StatusBadge } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { money } from '../lib/format'
import useFetch from '../lib/useFetch'

const SUGGESTIONS = [
  'Show me all hot leads', 'Which leads need follow-up tomorrow?', 'Which leads have the highest scores?',
  'Show me all qualified leads from Austin', 'What are the most common customer requirements?', 'Show overdue follow-ups',
  'Give me a pipeline overview', 'What are your payment terms?',
]

function inline(text) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith('**') ? <strong key={i} className="font-semibold text-slate-900">{part.slice(2, -2)}</strong> : <Fragment key={i}>{part}</Fragment>)
}

function RichText({ text }) {
  const blocks = []
  let list = null
  text.split('\n').forEach((line, i) => {
    const m = line.match(/^\s*[-•*]\s+(.*)/)
    if (m) {
      if (!list) { list = []; blocks.push({ type: 'ul', items: list }) }
      list.push(m[1])
    } else {
      list = null
      if (line.trim()) blocks.push({ type: 'p', text: line, key: i })
    }
  })
  return (
    <div className="space-y-2 text-sm leading-relaxed">
      {blocks.map((b, i) => b.type === 'ul'
        ? <ul key={i} className="list-disc space-y-1 pl-5">{b.items.map((it, j) => <li key={j}>{inline(it)}</li>)}</ul>
        : <p key={i} className="whitespace-pre-wrap">{inline(b.text)}</p>)}
    </div>
  )
}

function DataView({ data }) {
  if (!data) return null
  if (data.type === 'leads' && data.rows?.length) {
    return (
      <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200 bg-white">
        <table className="min-w-full text-xs">
          <thead className="bg-slate-50 text-slate-500"><tr>{['Lead', 'Score', 'Status', 'Location', 'Budget'].map((h) => <th key={h} className="px-3 py-2 text-left font-medium">{h}</th>)}</tr></thead>
          <tbody className="divide-y divide-slate-100">{data.rows.map((r) => (
            <tr key={r.id}><td className="px-3 py-2"><Link to={`/leads/${r.id}`} className="font-medium text-emerald-700 hover:underline">{r.name}</Link></td>
              <td className="px-3 py-2"><span className="mr-1 font-semibold">{r.score ?? '—'}</span><CategoryBadge category={r.category} /></td>
              <td className="px-3 py-2"><StatusBadge status={r.status} /></td><td className="px-3 py-2">{r.location || '—'}</td><td className="px-3 py-2">{money(r.budget, true)}</td></tr>
          ))}</tbody>
        </table>
      </div>
    )
  }
  if (data.type === 'email_draft') {
    return (
      <Link to={`/emails?draft=${data.draft.id}`} className="mt-3 flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800 hover:bg-emerald-100">
        <Mail size={14} /> Draft saved for {data.draft.lead} — review &amp; approve in Email Automation
      </Link>
    )
  }
  if (data.type === 'knowledge' && data.sources?.length) {
    return <div className="mt-2 flex flex-wrap gap-1">{data.sources.map((s, i) => <Pill key={i} className="bg-forest-50 text-forest-700">📄 {s.filename}</Pill>)}</div>
  }
  return null
}

export default function Assistant() {
  const toast = useToast()
  const [params, setParams] = useSearchParams()
  const leadId = params.get('lead') ? Number(params.get('lead')) : null
  const { data: leadData } = useFetch(leadId ? `/api/leads/${leadId}` : null)
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [sessionId, setSessionId] = useState(() => sessionStorage.getItem('assistant_session'))
  const endRef = useRef(null)

  useEffect(() => {
    if (!sessionId) return
    api.get(`/api/assistant/history?session_id=${sessionId}`).then((r) => setMessages(r.data)).catch(() => {})
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, busy])

  const send = async (text) => {
    const message = (text ?? input).trim()
    if (!message || busy) return
    setInput('')
    setMessages((m) => [...m, { role: 'user', content: message }])
    setBusy(true)
    try {
      const r = await api.post('/api/assistant/chat', { message, session_id: sessionId, lead_id: leadId })
      if (!sessionId) { setSessionId(r.data.session_id); sessionStorage.setItem('assistant_session', r.data.session_id) }
      setMessages((m) => [...m, { role: 'assistant', content: r.data.reply, data: r.data.data, pending: r.data.pending_action, method: r.data.method }])
    } catch (err) {
      setMessages((m) => [...m, { role: 'assistant', content: errorMessage(err, 'The assistant is unavailable right now.'), error: true }])
    } finally {
      setBusy(false)
    }
  }

  const resolve = async (idx, confirm) => {
    const msg = messages[idx]
    try {
      const r = await api.post('/api/assistant/confirm', { action_token: msg.pending.token, confirm })
      setMessages((m) => m.map((x, i) => (i === idx ? { ...x, pending: null, resolved: r.data.message } : x)))
      r.data.ok ? toast.success(r.data.message) : toast.error(r.data.message)
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  const reset = () => { setMessages([]); setSessionId(null); sessionStorage.removeItem('assistant_session') }
  const suggestions = leadId ? ["Summarize this customer's requirements", 'Generate a follow-up email for this lead', ...SUGGESTIONS.slice(0, 4)] : SUGGESTIONS

  return (
    <div className="fade-in flex h-[calc(100vh-7rem)] flex-col lg:h-[calc(100vh-4rem)]">
      <PageHeader title="AI Sales Assistant" subtitle="Ask about leads, follow-ups, pipeline or company knowledge. Answers come from live CRM data."
        actions={<button className="btn-secondary" onClick={reset}><RotateCcw size={16} /> New chat</button>} />

      {leadId && leadData && (
        <div className="mb-3 flex items-center gap-2 rounded-xl bg-forest-50 px-3 py-2 text-sm text-forest-900">
          <Sparkles size={14} /> Context: <Link to={`/leads/${leadId}`} className="font-medium underline">{leadData.lead.name}</Link>
          <button className="ml-auto rounded p-1 hover:bg-forest-100" onClick={() => setParams({})} aria-label="Clear lead context"><X size={14} /></button>
        </div>
      )}

      <div className="card flex min-h-0 flex-1 flex-col">
        <div className="flex-1 space-y-5 overflow-y-auto p-4 sm:p-6">
          {messages.length === 0 && (
            <div className="mx-auto max-w-2xl py-6 text-center">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-forest-800"><Bot className="text-emerald-300" /></div>
              <h2 className="mt-4 font-semibold text-forest-950">How can I help you sell today?</h2>
              <p className="mt-1 text-sm text-slate-500">I can query leads, follow-ups and analytics, summarise customers, draft emails (for your approval) and answer from the knowledge base.</p>
              <div className="mt-6 grid gap-2 sm:grid-cols-2">
                {suggestions.map((s) => <button key={s} onClick={() => send(s)} className="rounded-xl border border-slate-200 px-3 py-2.5 text-left text-sm text-slate-700 transition hover:border-emerald-300 hover:bg-emerald-50/50">{s}</button>)}
              </div>
            </div>
          )}
          {messages.map((m, i) => (
            <div key={i} className={`fade-in flex gap-3 ${m.role === 'user' ? 'flex-row-reverse' : ''}`}>
              <div className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${m.role === 'user' ? 'bg-slate-200 text-slate-600' : 'bg-forest-800 text-emerald-300'}`}>
                {m.role === 'user' ? <User size={16} /> : <Bot size={16} />}
              </div>
              <div className={`max-w-[85%] rounded-2xl px-4 py-3 ${m.role === 'user' ? 'bg-forest-800 text-white' : m.error ? 'bg-red-50 text-red-800' : 'bg-slate-50 text-slate-700'}`}>
                {m.role === 'user' ? <p className="whitespace-pre-wrap text-sm">{m.content}</p> : <RichText text={m.content} />}
                <DataView data={m.data} />
                {m.pending && (
                  <div className="mt-3 rounded-xl border border-amber-200 bg-white p-3">
                    <p className="flex items-center gap-2 text-xs font-medium text-amber-900"><ShieldCheck size={14} /> Confirmation required</p>
                    <p className="mt-1 text-sm text-slate-700">{m.pending.description}</p>
                    <div className="mt-2 flex gap-2">
                      <button className="btn-primary px-3 py-1.5 text-xs" onClick={() => resolve(i, true)}>Confirm</button>
                      <button className="btn-secondary px-3 py-1.5 text-xs" onClick={() => resolve(i, false)}>Cancel</button>
                    </div>
                  </div>
                )}
                {m.resolved && <p className="mt-2 text-xs font-medium text-emerald-700">✓ {m.resolved}</p>}
                {m.method && <p className="mt-2 text-[10px] uppercase tracking-wide text-slate-400">{m.method === 'llm' ? 'LLM agent · tool calling' : 'Rule-based router (no LLM key)'}</p>}
              </div>
            </div>
          ))}
          {busy && <div className="flex items-center gap-3 text-sm text-slate-500"><div className="flex h-8 w-8 items-center justify-center rounded-full bg-forest-800"><Spinner size={14} className="!text-emerald-300" /></div> Thinking…</div>}
          <div ref={endRef} />
        </div>
        <form onSubmit={(e) => { e.preventDefault(); send() }} className="flex gap-2 border-t border-slate-100 p-3">
          <input className="input" placeholder="Ask anything about your leads…" value={input} onChange={(e) => setInput(e.target.value)} maxLength={2000} disabled={busy} />
          <button className="btn-primary px-4" disabled={!input.trim() || busy} aria-label="Send"><Send size={16} /></button>
        </form>
      </div>
    </div>
  )
}
