import { useEffect, useState } from 'react'
import { ShieldCheck, ShieldAlert, CheckCircle2, AlertTriangle, RefreshCw } from 'lucide-react'
import { api } from '../api'

export function SecurityCenterPage() {
  const [auditData, setAuditData] = useState<any>(null)
  const [policies, setPolicies] = useState<any[]>([])
  const [verifyMsg, setVerifyMsg] = useState<any>(null)
  const [loading, setLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const [a, p] = await Promise.all([api.voiceguardAudit(), api.voiceguardPolicies()])
      setAuditData(a)
      setPolicies(p.policies || [])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const runIntegrityCheck = async () => {
    const res = await api.verifyAuditIntegrity()
    setVerifyMsg(res)
    load()
  }

  const summary = auditData?.summary || {}
  const integrity = verifyMsg || auditData?.integrity

  return (
    <div className="space-y-4">
      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-bold text-lg text-[#3B1F5C] dark:text-purple-100 flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-[#1F8F89]" />
            VoiceGuard Security & Audit Integrity Center
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Server-side allow-list, 6-state auth machine, and append-only SHA-256 hash-chained audit ledger.
          </p>
        </div>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={runIntegrityCheck}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#1F8F89] hover:bg-[#17726d] text-white text-xs font-bold"
          >
            <CheckCircle2 className="w-4 h-4" /> Verify SHA-256 Audit Chain
          </button>
          <button
            type="button"
            onClick={load}
            className="p-2 rounded-xl border border-purple-200 dark:border-purple-800"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        {[
          { label: 'Total Audit Events', val: summary.total_records ?? 0, color: 'text-[#3B1F5C] dark:text-white' },
          { label: 'Authorised (Permitted)', val: summary.permitted ?? 0, color: 'text-[#1F8F89]' },
          { label: 'Rejected / Blocked', val: summary.rejected ?? 0, color: 'text-[#E4580B]' },
          { label: 'Auth Failures', val: summary.auth_failures ?? 0, color: 'text-amber-600' },
          { label: 'Session Expirations', val: summary.expirations ?? 0, color: 'text-[#6B3FA0]' },
        ].map((k) => (
          <div
            key={k.label}
            className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-3.5 shadow-sm"
          >
            <div className="text-[11px] font-semibold text-slate-500">{k.label}</div>
            <div className={`text-2xl font-extrabold mt-1 ${k.color}`}>{k.val}</div>
          </div>
        ))}
      </div>

      {integrity && (
        <div
          className={`rounded-2xl p-4 border flex items-start gap-3 ${
            integrity.intact
              ? 'bg-teal-50/80 dark:bg-teal-950/30 border-[#1F8F89]/50 text-[#1F8F89]'
              : 'bg-red-50 dark:bg-red-950/40 border-red-400 text-red-700 dark:text-red-300'
          }`}
        >
          {integrity.intact ? <CheckCircle2 className="w-5 h-5 shrink-0 mt-0.5" /> : <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5" />}
          <div className="text-xs space-y-1">
            <div className="font-bold text-sm">
              Hash-Chain Integrity: {integrity.intact ? 'INTACT (Verified)' : `TAMPER DETECTED at seq #${integrity.broken_at_seq}`}
            </div>
            <div>{integrity.reason}</div>
            <div className="font-mono text-[11px] opacity-80 break-all">Head Hash: {integrity.head_hash}</div>
          </div>
        </div>
      )}

      {/* Allow-list Table */}
      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm space-y-3">
        <h3 className="font-bold text-sm text-[#3B1F5C] dark:text-purple-100">
          Server-Side Action Allow-List
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-purple-100 dark:border-purple-900/60 text-slate-500">
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Permission Level</th>
                <th className="py-2 pr-3">Auth Required</th>
                <th className="py-2 pr-3">Step-Up</th>
                <th className="py-2 pr-3">Explicit Confirm</th>
                <th className="py-2">Description</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-purple-50 dark:divide-purple-900/40">
              {policies.map((p) => (
                <tr key={p.action_name}>
                  <td className="py-2 pr-3 font-mono font-bold text-[#3B1F5C] dark:text-purple-200">{p.action_name}</td>
                  <td className="py-2 pr-3">
                    <span className="px-2 py-0.5 rounded-full bg-[#F4EFF9] dark:bg-purple-950 text-[#6B3FA0] dark:text-purple-200 font-semibold">
                      {p.permission_level}
                    </span>
                  </td>
                  <td className="py-2 pr-3">{p.requires_auth ? 'Yes' : 'No'}</td>
                  <td className="py-2 pr-3">{p.requires_stepup ? 'Yes' : 'No'}</td>
                  <td className="py-2 pr-3">{p.requires_confirmation ? 'Yes' : 'No'}</td>
                  <td className="py-2 text-slate-600 dark:text-slate-300">{p.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Audit Records */}
      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm space-y-3">
        <h3 className="font-bold text-sm text-[#3B1F5C] dark:text-purple-100 flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 text-[#E4580B]" />
          Append-Only Hash-Chained Audit Ledger
        </h3>
        <div className="overflow-x-auto max-h-96 overflow-y-auto">
          <table className="w-full text-xs text-left">
            <thead className="sticky top-0 bg-white dark:bg-[#1E1530]">
              <tr className="border-b border-purple-100 dark:border-purple-900/60 text-slate-500">
                <th className="py-2 pr-2">#</th>
                <th className="py-2 pr-2">Customer</th>
                <th className="py-2 pr-2">Action / Intent</th>
                <th className="py-2 pr-2">Auth</th>
                <th className="py-2 pr-2">Confirm</th>
                <th className="py-2 pr-2">Decision</th>
                <th className="py-2 pr-2">Outcome</th>
                <th className="py-2 pr-2">Reason</th>
                <th className="py-2">Hash (SHA-256)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-purple-50 dark:divide-purple-900/40">
              {(auditData?.records || []).map((r: any) => (
                <tr key={r.seq_num}>
                  <td className="py-2 pr-2 font-mono">{r.seq_num}</td>
                  <td className="py-2 pr-2 font-mono">{r.customer_id}</td>
                  <td className="py-2 pr-2">
                    <div className="font-semibold">{r.action}</div>
                    <div className="text-[11px] text-slate-400">{r.intent}</div>
                  </td>
                  <td className="py-2 pr-2 font-mono text-[11px]">{r.auth_state}</td>
                  <td className="py-2 pr-2 font-mono text-[11px]">{r.confirmation_state}</td>
                  <td className="py-2 pr-2">
                    <span
                      className={`px-2 py-0.5 rounded-full font-bold text-[11px] ${
                        r.authorization_decision === 'PERMITTED'
                          ? 'bg-teal-100 text-[#1F8F89]'
                          : r.authorization_decision === 'REJECTED'
                          ? 'bg-red-100 text-red-700'
                          : 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {r.authorization_decision}
                    </span>
                  </td>
                  <td className="py-2 pr-2 font-mono text-[11px]">{r.api_outcome}</td>
                  <td className="py-2 pr-2 max-w-xs truncate" title={r.decision_reason}>{r.decision_reason}</td>
                  <td className="py-2 font-mono text-[11px] text-slate-400" title={r.record_hash}>
                    {r.record_hash?.slice(0, 12)}…
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
