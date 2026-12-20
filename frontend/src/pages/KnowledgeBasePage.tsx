import { useEffect, useState } from 'react'
import { BookOpen, Search, ChevronDown, ChevronUp, FileText } from 'lucide-react'
import { api } from '../api'

export function KnowledgeBasePage() {
  const [meta, setMeta] = useState<any>(null)
  const [query, setQuery] = useState('FD ki interest rate kya hai?')
  const [result, setResult] = useState<any>(null)
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    api.ragSources().then(setMeta)
  }, [])

  const runSearch = async (q?: string) => {
    const text = (q ?? query).trim()
    if (!text) return
    setLoading(true)
    try {
      const res = await api.ragQuery(text, 4)
      setResult(res)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    runSearch('FD ki interest rate kya hai?')
  }, [])

  return (
    <div className="space-y-4">
      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-bold text-lg text-[#3B1F5C] dark:text-purple-100 flex items-center gap-2">
            <BookOpen className="w-5 h-5 text-[#1F8F89]" />
            Approved Knowledge Base & RAG Inspector
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {meta?.sample_disclosure || 'Grounded RAG over kb/ documents with abstention on low evidence.'}
          </p>
        </div>
        {meta && (
          <span className="px-3 py-1 rounded-full text-xs font-bold bg-[#F4EFF9] dark:bg-purple-950 text-[#6B3FA0] dark:text-purple-200">
            Retriever: {meta.backend.toUpperCase()} · {meta.total_chunks} chunks
          </span>
        )}
      </div>

      {/* Sources Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        {(meta?.sources || []).map((s: any) => (
          <div
            key={s.filename}
            className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-3.5 shadow-sm space-y-1"
          >
            <div className="flex items-center justify-between">
              <FileText className="w-4 h-4 text-[#6B3FA0]" />
              {s.is_sample && (
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                  SAMPLE KB
                </span>
              )}
            </div>
            <div className="font-bold text-xs text-[#3B1F5C] dark:text-purple-100 truncate">{s.filename}</div>
            <div className="text-[11px] text-slate-500">{s.chunk_count} chunks · {s.size_bytes} B</div>
          </div>
        ))}
      </div>

      {/* Interactive RAG Tester */}
      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm space-y-3">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            runSearch()
          }}
          className="flex gap-2"
        >
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Query KB in Hindi, English, or Hinglish..."
            className="flex-1 rounded-xl border border-purple-200 dark:border-purple-800 bg-[#F4EFF9] dark:bg-[#130D1F] px-3.5 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#6B3FA0] hover:bg-[#573284] text-white text-sm font-bold"
          >
            <Search className="w-4 h-4" /> Retrieve
          </button>
        </form>

        <div className="flex flex-wrap gap-1.5">
          {[
            'FD ki interest rate kya hai?',
            'What is an EMI?',
            'Savings account kholne ke liye kya KYC chahiye?',
            'Bitcoin crypto leverage margin policy?',
          ].map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => {
                setQuery(ex)
                runSearch(ex)
              }}
              className="text-xs px-2.5 py-1 rounded-full bg-[#F4EFF9] dark:bg-[#271C3E] text-[#6B3FA0] dark:text-purple-200"
            >
              {ex}
            </button>
          ))}
        </div>

        {result && (
          <div className="space-y-3 pt-2">
            <div
              className={`p-3.5 rounded-xl border text-sm ${
                result.abstain
                  ? 'bg-amber-50 dark:bg-amber-950/30 border-amber-300 text-amber-900 dark:text-amber-200'
                  : 'bg-teal-50/70 dark:bg-teal-950/30 border-[#1F8F89]/40 text-[#1B1530] dark:text-purple-50'
              }`}
            >
              <div className="font-bold text-xs uppercase mb-1">
                {result.blocked_injection
                  ? 'Blocked Prompt Injection'
                  : result.abstain
                  ? 'Abstained (Low KB Evidence)'
                  : `Grounded Answer (${result.sources?.join(', ')})`}
              </div>
              {result.answer}
            </div>

            <div className="space-y-2">
              {(result.chunks || []).map((c: any) => {
                const isOpen = !!expanded[c.chunk_id]
                return (
                  <div
                    key={c.chunk_id}
                    className="border border-purple-200/70 dark:border-purple-800/60 rounded-xl p-3 bg-[#F4EFF9]/50 dark:bg-[#271C3E]/50"
                  >
                    <button
                      type="button"
                      onClick={() => setExpanded((p) => ({ ...p, [c.chunk_id]: !p[c.chunk_id] }))}
                      className="w-full flex items-center justify-between text-xs font-bold text-[#3B1F5C] dark:text-purple-100"
                    >
                      <span>
                        {c.source} · {c.chunk_id}
                      </span>
                      <span className="flex items-center gap-2">
                        <span className="px-2 py-0.5 rounded-full bg-white dark:bg-[#130D1F] text-[#1F8F89]">
                          Score: {c.score}
                        </span>
                        {isOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                      </span>
                    </button>
                    {isOpen && (
                      <p className="mt-2 text-xs text-slate-600 dark:text-slate-300 leading-relaxed whitespace-pre-wrap">
                        {c.text}
                      </p>
                    )}
                  </div>
                )
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
