import { useRef, useState } from 'react'
import { AlertCircle, BookOpen, CheckCircle2, FileText, Search, Trash2, UploadCloud } from 'lucide-react'
import api, { errorMessage } from '../api/client'
import { ConfirmDialog, EmptyState, ErrorState, PageHeader, Pill, Skeleton, Spinner } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { label, timeAgo } from '../lib/format'
import useFetch from '../lib/useFetch'

const DOC_TYPES = ['catalog', 'brochure', 'pricing', 'faq', 'general']
const ACCEPT = '.pdf,.txt,.md,.csv'
const QUESTIONS = ['What is the price of an e-commerce store?', 'Is the upfront payment refundable?', 'Do you sign NDAs?', 'What support is included after launch?']

export default function Knowledge() {
  const toast = useToast()
  const { can } = useAuth()
  const { data: docs, loading, error, reload } = useFetch('/api/knowledge/documents')
  const [docType, setDocType] = useState('general')
  const [uploading, setUploading] = useState(false)
  const [drag, setDrag] = useState(false)
  const [toDelete, setToDelete] = useState(null)
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState(null)
  const [asking, setAsking] = useState(false)
  const fileRef = useRef(null)
  const canManage = can('admin', 'manager')

  const upload = async (file) => {
    if (!file) return
    if (!/\.(pdf|txt|md|csv)$/i.test(file.name)) return toast.error('Only PDF, TXT, MD or CSV files are supported')
    if (file.size > 10 * 1024 * 1024) return toast.error('File exceeds the 10 MB limit')
    const fd = new FormData()
    fd.append('file', file)
    fd.append('doc_type', docType)
    setUploading(true)
    try {
      const r = await api.post('/api/knowledge/documents', fd)
      r.data.status === 'ready' ? toast.success(`${r.data.filename} indexed into ${r.data.chunk_count} chunks`) : toast.error(`Processing failed: ${r.data.error}`)
      reload(true)
    } catch (err) {
      toast.error(errorMessage(err, 'Upload failed'))
    } finally {
      setUploading(false)
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  const ask = async (q) => {
    const text = (q ?? question).trim()
    if (text.length < 3) return
    setQuestion(text)
    setAsking(true)
    try {
      const r = await api.post('/api/knowledge/ask', { question: text })
      setAnswer(r.data)
    } catch (err) {
      toast.error(errorMessage(err, 'Could not get an answer'))
    } finally {
      setAsking(false)
    }
  }

  const doDelete = async () => {
    try {
      await api.delete(`/api/knowledge/documents/${toDelete.id}?confirm=true`)
      toast.success('Document removed from the knowledge base')
      setToDelete(null)
      reload(true)
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  return (
    <div className="fade-in">
      <PageHeader title="Knowledge Base" subtitle="Upload catalogs, brochures, pricing and FAQs. Answers are grounded in these documents (RAG) with sources." />

      <div className="grid gap-6 xl:grid-cols-5">
        <div className="space-y-6 xl:col-span-3">
          <div className="card p-5">
            <h2 className="mb-3 flex items-center gap-2 font-semibold text-forest-950"><Search size={16} className="text-emerald-600" /> Ask the knowledge base</h2>
            <form onSubmit={(e) => { e.preventDefault(); ask() }} className="flex gap-2">
              <input className="input" placeholder="e.g. What are your payment terms?" value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={1000} />
              <button className="btn-primary" disabled={asking || question.trim().length < 3}>{asking ? <Spinner size={16} className="!text-white" /> : 'Ask'}</button>
            </form>
            <div className="mt-3 flex flex-wrap gap-2">{QUESTIONS.map((q) => <button key={q} onClick={() => ask(q)} className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600 hover:bg-forest-50 hover:text-forest-800">{q}</button>)}</div>
            {answer && !asking && (
              <div className={`fade-in mt-4 rounded-xl border p-4 ${answer.found ? 'border-emerald-200 bg-emerald-50/50' : 'border-amber-200 bg-amber-50'}`}>
                <p className={`mb-2 flex items-center gap-1.5 text-xs font-medium ${answer.found ? 'text-emerald-800' : 'text-amber-800'}`}>
                  {answer.found ? <CheckCircle2 size={14} /> : <AlertCircle size={14} />}
                  {answer.found ? `Answer grounded in company documents (${answer.method})` : 'Not found in the knowledge base'}
                </p>
                <p className="whitespace-pre-line text-sm text-slate-800">{answer.answer}</p>
                {answer.sources.length > 0 && (
                  <div className="mt-4 space-y-2">
                    <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Sources</p>
                    {answer.sources.map((s, i) => (
                      <details key={i} className="rounded-lg bg-white px-3 py-2 text-xs">
                        <summary className="cursor-pointer text-slate-700"><span className="font-medium">[Source {i + 1}] {s.filename}</span>{s.page && ` · page ${s.page}`} · relevance {(s.score * 100).toFixed(0)}%</summary>
                        <p className="mt-2 whitespace-pre-line text-slate-500">{s.excerpt}</p>
                      </details>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>

          {canManage && (
            <div className="card p-5">
              <h2 className="mb-3 font-semibold text-forest-950">Upload documents</h2>
              <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
                <span className="text-slate-500">Document type:</span>
                {DOC_TYPES.map((t) => <button key={t} onClick={() => setDocType(t)} className={`rounded-full px-2.5 py-1 text-xs font-medium ${docType === t ? 'bg-forest-800 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>{label(t)}</button>)}
              </div>
              <div onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
                onDrop={(e) => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files[0]) }}
                onClick={() => !uploading && fileRef.current?.click()}
                className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition ${drag ? 'border-emerald-500 bg-emerald-50' : 'border-slate-200 hover:border-emerald-300 hover:bg-forest-50/40'}`}>
                {uploading ? <><Spinner size={28} /><p className="mt-3 text-sm text-slate-600">Extracting, chunking and embedding…</p></> : <>
                  <UploadCloud size={28} className="text-forest-600" />
                  <p className="mt-3 text-sm font-medium text-slate-700">Drop a file here or click to browse</p>
                  <p className="mt-1 text-xs text-slate-500">PDF, TXT, MD or CSV · max 10 MB</p>
                </>}
                <input ref={fileRef} type="file" accept={ACCEPT} className="hidden" onChange={(e) => upload(e.target.files[0])} />
              </div>
            </div>
          )}
        </div>

        <div className="card p-5 xl:col-span-2">
          <h2 className="mb-3 font-semibold text-forest-950">Indexed documents</h2>
          {error ? <ErrorState message={error} onRetry={reload} /> : loading ? <Skeleton className="h-32" /> : docs?.length === 0 ? (
            <EmptyState icon={BookOpen} title="No documents yet" description={canManage ? 'Upload your first document.' : 'An admin or manager can upload documents.'} />
          ) : (
            <ul className="divide-y divide-slate-100">{docs.map((d) => (
              <li key={d.id} className="flex items-start gap-3 py-3">
                <div className="rounded-lg bg-forest-50 p-2 text-forest-700"><FileText size={18} /></div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-800">{d.filename}</p>
                  <p className="text-xs text-slate-500">{label(d.doc_type)} · {(d.size_bytes / 1024).toFixed(1)} KB · {d.chunk_count} chunks · {timeAgo(d.created_at)}</p>
                  {d.error && <p className="mt-1 text-xs text-red-600">{d.error}</p>}
                </div>
                <Pill className={d.status === 'ready' ? 'bg-emerald-50 text-emerald-700' : d.status === 'failed' ? 'bg-red-50 text-red-600' : 'bg-amber-50 text-amber-800'}>{d.status}</Pill>
                {canManage && <button className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600" onClick={() => setToDelete(d)} aria-label={`Delete ${d.filename}`}><Trash2 size={15} /></button>}
              </li>
            ))}</ul>
          )}
        </div>
      </div>

      <ConfirmDialog open={!!toDelete} danger title="Remove document?" confirmLabel="Remove"
        message={`${toDelete?.filename} and its ${toDelete?.chunk_count} indexed chunks will be removed. The assistant will no longer use it.`}
        onCancel={() => setToDelete(null)} onConfirm={doDelete} />
    </div>
  )
}
