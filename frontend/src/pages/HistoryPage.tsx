import { useEffect, useState } from 'react'
import { MessageSquareText, RefreshCw } from 'lucide-react'
import { api } from '../api'

export function HistoryPage() {
  const [sessions, setSessions] = useState<any[]>([])
  const [loading, setLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const res = await api.history()
      setSessions(res.sessions || [])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  return (
    <div className="space-y-4">
      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm flex items-center justify-between">
        <div>
          <h2 className="font-bold text-lg text-[#3B1F5C] dark:text-purple-100 flex items-center gap-2">
            <MessageSquareText className="w-5 h-5 text-[#6B3FA0]" />
            Conversation History
          </h2>
          <p className="text-xs text-slate-500">
            Persisted SQLite session transcripts with detected language, intent, confidence, stage, and VoiceGuard decision.
          </p>
        </div>
        <button type="button" onClick={load} className="p-2 rounded-xl border border-purple-200 dark:border-purple-800">
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {sessions.length === 0 ? (
        <div className="bg-white dark:bg-[#1E1530] rounded-2xl p-8 text-center text-sm text-slate-500">
          No recorded conversation turns yet. Try chatting in Live Assistant or Demo Mode.
        </div>
      ) : (
        <div className="space-y-3">
          {sessions.map((s) => (
            <div
              key={s.session_id}
              className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm space-y-2.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-purple-100 dark:border-purple-900/50 text-xs">
                <span className="font-mono font-bold text-[#3B1F5C] dark:text-purple-200">
                  {s.session_id} · Customer {s.customer_id}
                </span>
                <div className="flex gap-2">
                  <span className="px-2 py-0.5 rounded-full bg-[#F4EFF9] dark:bg-purple-950 text-[#6B3FA0] dark:text-purple-200 font-semibold uppercase">
                    {s.detected_language}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-teal-50 dark:bg-teal-950 text-[#1F8F89] font-semibold">
                    {s.auth_state}
                  </span>
                </div>
              </div>
              <div className="space-y-2">
                {s.turns.map((t: any) => (
                  <div key={t.id} className="text-xs flex flex-col gap-0.5">
                    <div className="flex items-center gap-2">
                      <span
                        className={`font-bold uppercase ${
                          t.role === 'user' ? 'text-[#6B3FA0]' : 'text-[#1F8F89]'
                        }`}
                      >
                        {t.role}
                      </span>
                      {t.intent && <span className="text-slate-400">intent={t.intent}</span>}
                      {t.pipeline_stage && <span className="text-slate-400">stage={t.pipeline_stage}</span>}
                      {t.voiceguard_decision && <span className="text-slate-400">VG={t.voiceguard_decision}</span>}
                    </div>
                    <div className="text-slate-700 dark:text-slate-200 whitespace-pre-wrap">{t.text}</div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
