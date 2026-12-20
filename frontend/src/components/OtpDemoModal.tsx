import { useState } from 'react'
import { ShieldCheck, KeyRound, Lock, Timer, AlertTriangle } from 'lucide-react'
import { AuthState, CustomerSummary } from '../types'

interface Props {
  sessionId: string
  customerId: string
  customers: CustomerSummary[]
  authState: AuthState
  ttlRemaining: number
  demoOtp: string | null
  onChangeCustomer: (cid: string) => void
  onRequestOtp: () => Promise<void>
  onVerifyOtp: (code: string) => Promise<void>
  onExpireSession: () => Promise<void>
}

export function OtpDemoPanel({
  customerId,
  customers,
  authState,
  ttlRemaining,
  demoOtp,
  onChangeCustomer,
  onRequestOtp,
  onVerifyOtp,
  onExpireSession,
}: Props) {
  const [otpInput, setOtpInput] = useState('')
  const [busy, setBusy] = useState(false)

  const stateBadge =
    authState === 'VERIFIED'
      ? 'bg-[#1F8F89] text-white'
      : authState === 'LOCKED' || authState === 'SESSION_EXPIRED' || authState === 'FAILED'
      ? 'bg-[#E4580B] text-white'
      : authState === 'VERIFICATION_PENDING'
      ? 'bg-amber-400 text-[#1B1530]'
      : 'bg-slate-600 text-white'

  return (
    <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-[#6B3FA0] dark:text-purple-300" />
          <h3 className="font-bold text-sm text-[#3B1F5C] dark:text-purple-100">
            Separate Demo OTP Screen
          </h3>
        </div>
        <span className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${stateBadge}`}>
          {authState}
        </span>
      </div>

      <p className="text-xs text-slate-600 dark:text-slate-300">
        Simulated OTP appears ONLY on this separate demo screen. It is never spoken aloud, never logged in audit records, and never sent to the LLM.
      </p>

      <div className="space-y-2">
        <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">
          Synthetic Customer Profile
        </label>
        <div className="flex gap-2">
          <select
            value={customerId}
            onChange={(e) => onChangeCustomer(e.target.value)}
            className="flex-1 text-sm rounded-lg border border-purple-200 dark:border-purple-800 bg-[#F4EFF9] dark:bg-[#130D1F] px-2.5 py-1.5"
          >
            {customers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.id} · {c.full_name} ({c.segment})
              </option>
            ))}
          </select>
          <button
            type="button"
            disabled={busy || authState === 'LOCKED'}
            onClick={async () => {
              setBusy(true)
              try {
                await onRequestOtp()
              } finally {
                setBusy(false)
              }
            }}
            className="px-3 py-1.5 rounded-lg bg-[#1F8F89] hover:bg-[#197872] disabled:opacity-50 text-white text-xs font-bold whitespace-nowrap"
          >
            Send Demo OTP
          </button>
        </div>
      </div>

      {demoOtp && (
        <div className="border-2 border-dashed border-[#E4580B] bg-orange-50/70 dark:bg-orange-950/30 rounded-xl p-2.5 flex items-center justify-between">
          <div>
            <div className="text-[11px] font-semibold text-[#E4580B] uppercase">
              Separate Demo Device Screen
            </div>
            <div className="font-mono text-xl font-extrabold tracking-widest text-[#3B1F5C] dark:text-orange-200">
              {demoOtp}
            </div>
          </div>
          <button
            type="button"
            onClick={() => setOtpInput(demoOtp)}
            className="text-xs font-semibold px-2.5 py-1 rounded-md bg-white dark:bg-[#2A1E42] border border-[#E4580B]/40 text-[#E4580B]"
          >
            Fill
          </button>
        </div>
      )}

      <div className="flex gap-2">
        <div className="relative flex-1">
          <KeyRound className="w-4 h-4 absolute left-2.5 top-2.5 text-slate-400" />
          <input
            type="text"
            inputMode="numeric"
            maxLength={6}
            value={otpInput}
            onChange={(e) => setOtpInput(e.target.value)}
            placeholder="Enter 6-digit OTP"
            className="w-full pl-8 pr-2 py-1.5 text-sm rounded-lg border border-purple-200 dark:border-purple-800 bg-[#F4EFF9] dark:bg-[#130D1F]"
          />
        </div>
        <button
          type="button"
          disabled={busy || !otpInput.trim() || authState === 'LOCKED'}
          onClick={async () => {
            setBusy(true)
            try {
              await onVerifyOtp(otpInput)
              setOtpInput('')
            } finally {
              setBusy(false)
            }
          }}
          className="px-4 py-1.5 rounded-lg bg-[#6B3FA0] hover:bg-[#573284] disabled:opacity-50 text-white text-xs font-bold"
        >
          Verify
        </button>
      </div>

      {authState === 'VERIFIED' && (
        <div className="flex items-center justify-between pt-1 border-t border-purple-100 dark:border-purple-900/50 text-xs">
          <span className="flex items-center gap-1 text-[#1F8F89] font-semibold">
            <Timer className="w-3.5 h-3.5" /> Session TTL: {ttlRemaining}s
          </span>
          <button
            type="button"
            onClick={onExpireSession}
            className="text-red-600 dark:text-red-400 font-semibold hover:underline"
          >
            Force Expire Session
          </button>
        </div>
      )}

      {authState === 'LOCKED' && (
        <div className="flex items-center gap-2 text-xs text-red-600 dark:text-red-400 font-semibold bg-red-50 dark:bg-red-950/40 p-2 rounded-lg">
          <Lock className="w-4 h-4 shrink-0" />
          Session locked after 3 failed attempts. Use Reset Demo or start a fresh session.
        </div>
      )}

      {authState === 'FAILED' && (
        <div className="flex items-center gap-2 text-xs text-[#E4580B] font-semibold">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          Incorrect OTP. 3 failed attempts will lock the session.
        </div>
      )}
    </div>
  )
}
