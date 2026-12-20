import { useEffect, useState } from 'react'
import { BarChart3, RefreshCw } from 'lucide-react'
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  CartesianGrid,
} from 'recharts'
import { api } from '../api'

const COLORS = ['#6B3FA0', '#1F8F89', '#E4580B', '#3B1F5C', '#F59E0B']

export function AnalyticsPage() {
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      setData(await api.analytics())
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const kpis = data?.kpis || {}
  const charts = data?.charts || {}

  return (
    <div className="space-y-4">
      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-[#6B3FA0]" />
            <h2 className="font-bold text-lg text-[#3B1F5C] dark:text-purple-100">
              Operations Analytics
            </h2>
            <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-teal-100 text-[#1F8F89]">
              REAL SQLITE TELEMETRY (No Fabricated Stats)
            </span>
          </div>
          <p className="text-xs text-slate-500">
            Computed directly from live SQLite sessions, conversation turns, escalations, and VoiceGuard telemetry events.
          </p>
        </div>
        <button type="button" onClick={load} className="p-2 rounded-xl border border-purple-200 dark:border-purple-800">
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          { label: 'Total Calls / Sessions', val: kpis.total_calls ?? 0 },
          { label: 'Resolved Turns', val: kpis.resolved_requests ?? 0 },
          { label: 'Escalations', val: kpis.escalations ?? 0 },
          { label: 'Failed Auth', val: kpis.failed_auth ?? 0 },
          { label: 'API Failures', val: kpis.api_failures ?? 0 },
          { label: 'Avg Latency (ms)', val: kpis.avg_response_ms ?? 0 },
        ].map((k) => (
          <div
            key={k.label}
            className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-3.5 shadow-sm"
          >
            <div className="text-[11px] font-semibold text-slate-500">{k.label}</div>
            <div className="text-2xl font-extrabold text-[#3B1F5C] dark:text-white mt-1">{k.val}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm">
          <h3 className="font-bold text-sm text-[#3B1F5C] dark:text-purple-100 mb-3">Language Mix</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={charts.language_mix || []} dataKey="value" nameKey="name" outerRadius={80} label>
                  {(charts.language_mix || []).map((_: any, i: number) => (
                    <Cell key={i} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm">
          <h3 className="font-bold text-sm text-[#3B1F5C] dark:text-purple-100 mb-3">Intent Categories</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.intent_categories || []}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="value" fill="#6B3FA0" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm">
          <h3 className="font-bold text-sm text-[#3B1F5C] dark:text-purple-100 mb-3">Resolution Breakdown</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.resolution_breakdown || []}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="value" fill="#1F8F89" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm">
          <h3 className="font-bold text-sm text-[#3B1F5C] dark:text-purple-100 mb-3">Auth Success vs Failures & Blocks</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.auth_comparison || []}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" fill="#E4580B" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm space-y-2">
        <h3 className="font-bold text-sm text-[#3B1F5C] dark:text-purple-100">Recent Telemetry Activity</h3>
        <div className="max-h-56 overflow-y-auto divide-y divide-purple-50 dark:divide-purple-900/40 text-xs">
          {(data?.recent_activity || []).map((e: any) => (
            <div key={e.id} className="py-1.5 flex items-center justify-between gap-2">
              <div>
                <span className="font-bold text-[#6B3FA0]">{e.event_type}</span> · {e.intent} ({e.language}) —{' '}
                <span className="text-slate-500">{e.details}</span>
              </div>
              {typeof e.latency_ms === 'number' && <span className="font-mono text-slate-400">{e.latency_ms}ms</span>}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
