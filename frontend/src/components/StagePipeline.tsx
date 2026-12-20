import { CheckCircle2, ShieldAlert, ArrowUpRight, CircleDot } from 'lucide-react'
import { PipelineStage } from '../types'

const STEPS: { key: PipelineStage; label: string }[] = [
  { key: 'LISTENING', label: 'Listening' },
  { key: 'PROCESSING', label: 'Processing' },
  { key: 'AUTHENTICATION', label: 'Authenticating' },
  { key: 'AUTHORIZING', label: 'Authorising' },
  { key: 'EXECUTING', label: 'Executing' },
  { key: 'COMPLETED', label: 'Completed' },
]

export function StagePipeline({ stage }: { stage: PipelineStage }) {
  const isTerminalError = stage === 'REJECTED'
  const isEscalated = stage === 'ESCALATED'

  const activeIdx =
    stage === 'IDLE'
      ? -1
      : stage === 'CLARIFYING'
      ? 1
      : isTerminalError || isEscalated
      ? 4
      : STEPS.findIndex((s) => s.key === stage)

  return (
    <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-xl p-3 shadow-sm">
      <div className="flex items-center justify-between mb-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-[#3B1F5C] dark:text-purple-200">
          Pipeline Stage Trace
        </span>
        <span
          className={`text-xs font-bold px-2.5 py-0.5 rounded-full ${
            isTerminalError
              ? 'bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300'
              : isEscalated
              ? 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300'
              : stage === 'COMPLETED'
              ? 'bg-teal-100 text-[#1F8F89] dark:bg-teal-950 dark:text-teal-300'
              : 'bg-purple-100 text-[#6B3FA0] dark:bg-purple-950 dark:text-purple-200'
          }`}
        >
          {stage}
        </span>
      </div>

      <div className="grid grid-cols-3 sm:grid-cols-6 gap-1.5">
        {STEPS.map((s, idx) => {
          const isFinalStep = idx === STEPS.length - 1
          const done = !isTerminalError && !isEscalated && activeIdx > idx
          const current = activeIdx === idx || (isFinalStep && (isTerminalError || isEscalated))
          let badgeClass =
            'bg-slate-100 text-slate-500 dark:bg-slate-800/60 dark:text-slate-400 border-transparent'
          if (done || (isFinalStep && stage === 'COMPLETED')) {
            badgeClass = 'bg-teal-50 text-[#1F8F89] border-[#1F8F89]/40 dark:bg-teal-950/60 dark:text-teal-300'
          } else if (current && isTerminalError) {
            badgeClass = 'bg-red-50 text-red-600 border-red-400 dark:bg-red-950/60 dark:text-red-300'
          } else if (current && isEscalated) {
            badgeClass = 'bg-orange-50 text-[#E4580B] border-[#E4580B]/40 dark:bg-orange-950/60 dark:text-orange-300'
          } else if (current) {
            badgeClass = 'bg-purple-100 text-[#3B1F5C] border-[#6B3FA0] dark:bg-purple-900/60 dark:text-purple-100'
          }

          return (
            <div
              key={s.key}
              className={`border rounded-lg px-2 py-1.5 flex items-center gap-1.5 text-[11px] font-semibold transition-all ${badgeClass}`}
            >
              {isFinalStep && isTerminalError ? (
                <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
              ) : isFinalStep && isEscalated ? (
                <ArrowUpRight className="w-3.5 h-3.5 shrink-0" />
              ) : done || (isFinalStep && stage === 'COMPLETED') ? (
                <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
              ) : (
                <CircleDot className="w-3.5 h-3.5 shrink-0" />
              )}
              <span className="truncate">
                {isFinalStep && isTerminalError
                  ? 'Rejected'
                  : isFinalStep && isEscalated
                  ? 'Escalated'
                  : s.label}
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}
