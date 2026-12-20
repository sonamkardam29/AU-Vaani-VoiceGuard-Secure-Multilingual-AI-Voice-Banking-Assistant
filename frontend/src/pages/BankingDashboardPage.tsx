import { useEffect, useState } from 'react'
import { CreditCard, Wallet, Landmark, RefreshCw, Database } from 'lucide-react'
import { api } from '../api'
import { CustomerSummary } from '../types'

interface Props {
  customers: CustomerSummary[]
  selectedCustomerId: string
  onSelectCustomer: (cid: string) => void
}

export function BankingDashboardPage({ customers, selectedCustomerId, onSelectCustomer }: Props) {
  const [data, setData] = useState<any>(null)
  const [fdInfo, setFdInfo] = useState<any>(null)
  const [loading, setLoading] = useState(false)

  const load = async (cid: string) => {
    setLoading(true)
    try {
      const [ov, fd] = await Promise.all([api.customerOverview(cid), api.fdRates()])
      setData(ov)
      setFdInfo(fd)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load(selectedCustomerId)
  }, [selectedCustomerId])

  return (
    <div className="space-y-4">
      <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="font-bold text-lg text-[#3B1F5C] dark:text-purple-100">
              Mock Core Banking Dashboard
            </h2>
            <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300">
              SYNTHETIC DEMO DATA ({customers.length} customers)
            </span>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Inspect live SQLite state updated when VoiceGuard-authorized actions execute.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={selectedCustomerId}
            onChange={(e) => onSelectCustomer(e.target.value)}
            className="text-sm rounded-xl border border-purple-200 dark:border-purple-800 bg-[#F4EFF9] dark:bg-[#130D1F] px-3 py-1.5"
          >
            {customers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.id} · {c.full_name} ({c.city})
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => load(selectedCustomerId)}
            className="p-2 rounded-xl border border-purple-200 dark:border-purple-800 hover:bg-purple-50 dark:hover:bg-purple-950"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {data && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm space-y-1">
              <div className="flex items-center gap-2 text-xs font-semibold text-[#6B3FA0] dark:text-purple-300">
                <Wallet className="w-4 h-4" /> Savings Account (Masked)
              </div>
              <div className="text-2xl font-extrabold text-[#3B1F5C] dark:text-white">
                {data.account?.balance_formatted}
              </div>
              <div className="text-xs font-mono text-slate-500">{data.account?.account_number_masked}</div>
              <div className="text-xs text-slate-500">{data.account?.branch_name}</div>
            </div>

            <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm space-y-1">
              <div className="flex items-center gap-2 text-xs font-semibold text-[#1F8F89]">
                <Landmark className="w-4 h-4" /> Active Loan / EMI
              </div>
              {data.loan ? (
                <>
                  <div className="text-2xl font-extrabold text-[#3B1F5C] dark:text-white">
                    {data.loan.emi_formatted} <span className="text-xs font-normal">/ mo</span>
                  </div>
                  <div className="text-xs font-mono text-slate-500">
                    {data.loan.loan_account_masked} · Due {data.loan.emi_due_date}
                  </div>
                  <div className="text-xs text-slate-500">
                    Outstanding: {data.loan.outstanding_formatted} ({data.loan.loan_type})
                  </div>
                </>
              ) : (
                <div className="text-sm text-slate-500">No active loan</div>
              )}
            </div>

            <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm space-y-1">
              <div className="flex items-center gap-2 text-xs font-semibold text-[#E4580B]">
                <Database className="w-4 h-4" /> Customer Identity
              </div>
              <div className="text-lg font-bold text-[#3B1F5C] dark:text-white">{data.customer.full_name}</div>
              <div className="text-xs font-mono text-slate-500">{data.customer.cif_masked} · {data.customer.phone_masked}</div>
              <div className="text-xs text-slate-500">
                Segment: {data.customer.segment} · Preferred: {data.customer.preferred_language}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm space-y-3">
              <h3 className="font-bold text-sm text-[#3B1F5C] dark:text-purple-100 flex items-center gap-2">
                <CreditCard className="w-4 h-4 text-[#6B3FA0]" /> Cards & Channel Controls
              </h3>
              <div className="space-y-2.5">
                {data.cards.map((c: any) => (
                  <div
                    key={c.card_id}
                    className="p-3 rounded-xl bg-[#F4EFF9] dark:bg-[#271C3E] border border-purple-200/60 dark:border-purple-800/60 flex flex-wrap items-center justify-between gap-2"
                  >
                    <div>
                      <div className="font-bold text-sm text-[#3B1F5C] dark:text-white">
                        {c.card_type} ({c.network}) · {c.card_masked}
                      </div>
                      <div className="flex flex-wrap gap-1.5 mt-1 text-[11px]">
                        <span className={`px-2 py-0.5 rounded-full font-semibold ${c.atm_enabled ? 'bg-teal-100 text-[#1F8F89]' : 'bg-slate-200 text-slate-600'}`}>
                          ATM: {c.atm_enabled ? 'ON' : 'OFF'}
                        </span>
                        <span className={`px-2 py-0.5 rounded-full font-semibold ${c.ecom_enabled ? 'bg-teal-100 text-[#1F8F89]' : 'bg-slate-200 text-slate-600'}`}>
                          E-Com: {c.ecom_enabled ? 'ON' : 'OFF'}
                        </span>
                        <span className={`px-2 py-0.5 rounded-full font-semibold ${c.pos_enabled ? 'bg-teal-100 text-[#1F8F89]' : 'bg-slate-200 text-slate-600'}`}>
                          POS: {c.pos_enabled ? 'ON' : 'OFF'}
                        </span>
                        <span className={`px-2 py-0.5 rounded-full font-semibold ${c.intl_enabled ? 'bg-teal-100 text-[#1F8F89]' : 'bg-slate-200 text-slate-600'}`}>
                          Intl: {c.intl_enabled ? 'ON' : 'OFF'}
                        </span>
                      </div>
                    </div>
                    <span
                      className={`px-2.5 py-1 rounded-full text-xs font-bold ${
                        c.status === 'ACTIVE'
                          ? 'bg-[#1F8F89] text-white'
                          : 'bg-[#E4580B] text-white'
                      }`}
                    >
                      {c.status}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm space-y-3">
              <h3 className="font-bold text-sm text-[#3B1F5C] dark:text-purple-100">
                Recent Synthetic Transactions
              </h3>
              <div className="divide-y divide-purple-100 dark:divide-purple-900/50 text-xs">
                {data.transactions.map((t: any) => (
                  <div key={t.id} className="py-2 flex items-center justify-between gap-2">
                    <div>
                      <div className="font-semibold text-[#3B1F5C] dark:text-purple-100">{t.description}</div>
                      <div className="text-slate-500">{t.date} · {t.channel} · {t.category}</div>
                    </div>
                    <span className={`font-bold ${t.txn_type === 'CREDIT' ? 'text-[#1F8F89]' : 'text-[#E4580B]'}`}>
                      {t.txn_type === 'CREDIT' ? '+' : '-'}{t.amount_formatted}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {fdInfo && (
            <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-4 shadow-sm space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="font-bold text-sm text-[#3B1F5C] dark:text-purple-100">
                  FD Rates Policy (KB-Grounded, Never Fabricated)
                </h3>
                <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-purple-100 dark:bg-purple-950 text-[#6B3FA0] dark:text-purple-200">
                  {fdInfo.data_label}
                </span>
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-300">{fdInfo.disclaimer}</p>
            </div>
          )}
        </>
      )}
    </div>
  )
}
