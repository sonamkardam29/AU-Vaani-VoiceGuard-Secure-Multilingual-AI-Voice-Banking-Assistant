import { useEffect, useState } from 'react'
import { Headphones, CheckCircle2, RefreshCw } from 'lucide-react'
import { api } from '../api'

export function EscalationCenterPage() {
  const [tickets, setTickets] = useState<any[]>([])
  const [notes, setNotes] = useState<Record<string, string>>({})
  const [loading, setLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const res = await api.escalations()
      setTickets(res.tickets || [])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const resolve = async (tid: string) => {
    await api.resolveEscalation(tid, 'RESOLVED', notes[tid] || 'Resolved by human banking officer.')
    await load()
  }

  return (
    <div className="space-y-4">
      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm flex items-center justify-between">
        <div>
          <h2 className="font-bold text-lg text-[#3B1F5C] dark:text-purple-100 flex items-center gap-2">
            <Headphones className="w-5 h-5 text-[#E4580B]" />
            Human Escalation & Handover Center
          </h2>
          <p className="text-xs text-slate-500">
            Context-rich handover tickets generated on fraud signals, frustration, session lock, abstention, or explicit agent requests.
          </p>
        </div>
        <button type="button" onClick={load} className="p-2 rounded-xl border border-purple-200 dark:border-purple-800">
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      <div className="space-y-3">
        {tickets.map((t) => (
          <div
            key={t.ticket_id}
            className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm space-y-2.5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono font-bold text-sm text-[#3B1F5C] dark:text-purple-100">{t.ticket_id}</span>
                <span className="text-xs text-slate-500">
                  {t.customer_name || 'Caller'} ({t.customer_id || 'Unidentified'})
                </span>
                <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-[#F4EFF9] dark:bg-purple-950 text-[#6B3FA0] dark:text-purple-200 uppercase">
                  {t.language}
                </span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                    t.urgency === 'HIGH' || t.urgency === 'CRITICAL'
                      ? 'bg-red-100 text-red-700'
                      : 'bg-amber-100 text-amber-800'
                  }`}
                >
                  {t.urgency}
                </span>
              </div>
              <span
                className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${
                  t.status === 'RESOLVED' ? 'bg-[#1F8F89] text-white' : 'bg-[#E4580B] text-white'
                }`}
              >
                {t.status}
              </span>
            </div>

            <div className="text-xs text-slate-600 dark:text-slate-300">
              <strong>Intent:</strong> {t.intent} · <strong>Auth:</strong> {t.auth_state} · <strong>Reason:</strong> {t.reason}
            </div>
            <div className="text-sm text-[#1B1530] dark:text-purple-50 bg-[#F4EFF9] dark:bg-[#271C3E] rounded-xl p-3">
              {t.summary}
            </div>

            {t.recent_turns && t.recent_turns.length > 0 && (
              <div className="text-xs text-slate-500 space-y-0.5">
                <div className="font-semibold">Attached Context Turns:</div>
                {t.recent_turns.map((line: string, i: number) => (
                  <div key={i} className="font-mono text-[11px]">
                    • {line}
                  </div>
                ))}
              </div>
            )}

            {t.status !== 'RESOLVED' ? (
              <div className="flex flex-wrap gap-2 pt-1">
                <input
                  type="text"
                  value={notes[t.ticket_id] || ''}
                  onChange={(e) => setNotes((p) => ({ ...p, [t.ticket_id]: e.target.value }))}
                  placeholder="Resolution notes..."
                  className="flex-1 min-w-[200px] text-xs rounded-xl border border-purple-200 dark:border-purple-800 bg-[#F4EFF9] dark:bg-[#130D1F] px-3 py-1.5"
                />
                <button
                  type="button"
                  onClick={() => resolve(t.ticket_id)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#1F8F89] hover:bg-[#17726d] text-white text-xs font-bold"
                >
                  <CheckCircle2 className="w-4 h-4" /> Mark Resolved
                </button>
              </div>
            ) : (
              t.agent_notes && (
                <div className="text-xs text-[#1F8F89] font-semibold">
                  Resolution Note: {t.agent_notes}
                </div>
              )
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
