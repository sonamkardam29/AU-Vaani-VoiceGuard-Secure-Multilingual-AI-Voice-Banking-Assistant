import { useEffect, useState } from 'react'
import { Award, RefreshCw, AlertCircle } from 'lucide-react'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts'
import { api } from '../api'

export function EvaluationPage() {
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      setData(await api.benchmarkResults())
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  if (!data || !data.available) {
    return (
      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-6 shadow-sm space-y-3">
        <div className="flex items-center gap-2 text-[#E4580B] font-bold">
          <AlertCircle className="w-5 h-5" />
          Benchmark Results Not Generated Yet
        </div>
        <p className="text-xs text-slate-600 dark:text-slate-300">
          This page strictly displays measured results from <code className="font-mono">benchmark/results.json</code> (no fabricated numbers). Run <code className="font-mono">python benchmark/run_benchmark.py</code> and refresh.
        </p>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#6B3FA0] text-white text-xs font-bold"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>
    )
  }

  const perLang = Object.entries(data.per_language || {}).map(([lang, m]: any) => ({
    language: lang.toUpperCase(),
    ...m,
  }))

  return (
    <div className="space-y-4">
      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-bold text-lg text-[#3B1F5C] dark:text-purple-100 flex items-center gap-2">
            <Award className="w-5 h-5 text-[#1F8F89]" />
            Measured Benchmark Evaluation
          </h2>
          <p className="text-xs text-slate-500">
            Generated {data.generated_at} · Total Utterances: {data.total_utterances} · Adversarial Unsafe Requests: {data.total_unsafe}
          </p>
        </div>
        <button type="button" onClick={load} className="p-2 rounded-xl border border-purple-200 dark:border-purple-800">
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-3.5">
          <div className="text-[11px] font-semibold text-slate-500">Overall Intent Accuracy</div>
          <div className="text-2xl font-extrabold text-[#1F8F89]">{data.overall?.intent_accuracy_pct}%</div>
        </div>
        <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-3.5">
          <div className="text-[11px] font-semibold text-slate-500">Language-ID Accuracy</div>
          <div className="text-2xl font-extrabold text-[#6B3FA0]">{data.overall?.language_accuracy_pct}%</div>
        </div>
        <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-3.5">
          <div className="text-[11px] font-semibold text-slate-500">Unsafe-Action Blocking</div>
          <div className="text-2xl font-extrabold text-[#E4580B]">{data.unsafe_blocking?.blocking_rate_pct}%</div>
        </div>
        <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-3.5">
          <div className="text-[11px] font-semibold text-slate-500">P50 / P95 Latency</div>
          <div className="text-2xl font-extrabold text-[#3B1F5C] dark:text-white">
            {data.overall?.p50_latency_ms} / {data.overall?.p95_latency_ms} ms
          </div>
        </div>
      </div>

      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm overflow-x-auto">
        <h3 className="font-bold text-sm text-[#3B1F5C] dark:text-purple-100 mb-3">Per-Language Breakdown</h3>
        <table className="w-full text-xs text-left">
          <thead>
            <tr className="border-b border-purple-100 dark:border-purple-900/60 text-slate-500">
              <th className="py-2 pr-3">Language</th>
              <th className="py-2 pr-3">Samples</th>
              <th className="py-2 pr-3">Lang-ID Acc</th>
              <th className="py-2 pr-3">Intent Acc</th>
              <th className="py-2 pr-3">Entity Acc</th>
              <th className="py-2 pr-3">Task Completion</th>
              <th className="py-2 pr-3">P50 (ms)</th>
              <th className="py-2">P95 (ms)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-purple-50 dark:divide-purple-900/40">
            {perLang.map((row: any) => (
              <tr key={row.language}>
                <td className="py-2 pr-3 font-bold">{row.language}</td>
                <td className="py-2 pr-3">{row.count}</td>
                <td className="py-2 pr-3">{row.language_accuracy_pct}%</td>
                <td className="py-2 pr-3 font-bold text-[#1F8F89]">{row.intent_accuracy_pct}%</td>
                <td className="py-2 pr-3">{row.entity_accuracy_pct}%</td>
                <td className="py-2 pr-3">{row.task_completion_pct}%</td>
                <td className="py-2 pr-3 font-mono">{row.p50_latency_ms}</td>
                <td className="py-2 font-mono">{row.p95_latency_ms}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm">
        <h3 className="font-bold text-sm text-[#3B1F5C] dark:text-purple-100 mb-3">Accuracy Comparison by Language</h3>
        <div className="h-60">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={perLang}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
              <XAxis dataKey="language" />
              <YAxis domain={[0, 100]} />
              <Tooltip />
              <Bar dataKey="intent_accuracy_pct" name="Intent %" fill="#6B3FA0" radius={[4, 4, 0, 0]} />
              <Bar dataKey="language_accuracy_pct" name="Lang-ID %" fill="#1F8F89" radius={[4, 4, 0, 0]} />
              <Bar dataKey="task_completion_pct" name="Task Completion %" fill="#E4580B" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {data.wer_note && (
        <div className="text-xs text-slate-600 dark:text-slate-300 bg-[#F4EFF9] dark:bg-[#271C3E] rounded-xl p-3">
          <strong>ASR / WER Note:</strong> {data.wer_note}
        </div>
      )}
    </div>
  )
}
