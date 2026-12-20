import { ArrowRight, ShieldCheck, Mic, BookOpen, Headphones, Lock, AlertCircle } from 'lucide-react'
import { TabKey } from '../types'

interface Props {
  onNavigate: (tab: TabKey) => void
}

export function LandingPage({ onNavigate }: Props) {
  const journeys = [
    {
      num: '01',
      title: 'FD Interest Rate Enquiry',
      lang: 'Hinglish / Hindi / English',
      desc: 'Grounded strictly in kb/ documents. Asks deposit tenure if missing and never invents bank rates.',
      badge: 'No Auth Needed',
    },
    {
      num: '02',
      title: 'Loan EMI & Due Date',
      lang: 'Personalised Read',
      desc: 'VoiceGuard enforces simulated OTP verification before fetching masked loan numbers and due dates.',
      badge: 'VERIFIED Required',
    },
    {
      num: '03',
      title: 'Lost Card Blocking',
      lang: 'Sensitive Write',
      desc: 'Multi-card identification, temporary vs permanent mode, explicit confirmation nonce, and DB readback.',
      badge: 'Step-Up + Confirm',
    },
    {
      num: '04',
      title: 'Human Escalation',
      lang: 'Context Handover',
      desc: 'Urgent fraud, frustration, or explicit agent requests generate a rich ticket in the Escalation Center.',
      badge: 'Priority Handover',
    },
  ]

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-[#3B1F5C] via-[#4D2A78] to-[#1F8F89] text-white p-6 sm:p-10 shadow-xl">
        <div className="max-w-3xl space-y-4">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/15 backdrop-blur text-xs font-semibold">
            <ShieldCheck className="w-4 h-4 text-[#E4580B]" />
            AUreka Hackathon 2026 · Team VoxGuard · UC3 Multilingual Inbound Voice Agent
          </div>
          <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight leading-tight">
            AU Vaani + VoiceGuard
          </h1>
          <p className="text-base sm:text-lg text-purple-100 font-medium">
            Your Language. Your Bank. Your Voice. Secured by Design.
          </p>
          <p className="text-sm text-purple-200 max-w-2xl">
            Two independent layers: <strong>AU Vaani</strong> converses naturally in Hindi, English, and Hinglish with real-time barge-in and RAG grounding, while <strong>VoiceGuard</strong> enforces server-side auth, allow-lists, explicit confirmation, and a SHA-256 hash-chained audit ledger.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <button
              type="button"
              onClick={() => onNavigate('assistant')}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#E4580B] hover:bg-[#cf4e08] text-white font-bold text-sm shadow-lg transition"
            >
              <Mic className="w-4 h-4" /> Launch Live Voice Assistant
              <ArrowRight className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => onNavigate('demo')}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-white/15 hover:bg-white/25 text-white font-bold text-sm backdrop-blur transition"
            >
              One-Click Demo Mode
            </button>
            <button
              type="button"
              onClick={() => onNavigate('security')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-white/30 hover:bg-white/10 text-white font-semibold text-sm transition"
            >
              <Lock className="w-4 h-4" /> VoiceGuard Security Center
            </button>
          </div>
        </div>
      </section>

      <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {journeys.map((j) => (
          <div
            key={j.num}
            className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-5 shadow-sm flex flex-col justify-between gap-3"
          >
            <div>
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-extrabold text-[#E4580B]">JOURNEY {j.num}</span>
                <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-[#F4EFF9] dark:bg-purple-950 text-[#6B3FA0] dark:text-purple-200">
                  {j.badge}
                </span>
              </div>
              <h3 className="font-bold text-base text-[#3B1F5C] dark:text-purple-100">{j.title}</h3>
              <div className="text-xs text-[#1F8F89] font-semibold mb-1.5">{j.lang}</div>
              <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">{j.desc}</p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('demo')}
              className="text-xs font-bold text-[#6B3FA0] dark:text-purple-300 inline-flex items-center gap-1 hover:underline"
            >
              Run in Demo Mode <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        ))}
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white dark:bg-[#1E1530] border border-purple-200/70 dark:border-purple-900/60 rounded-2xl p-5 shadow-sm space-y-2">
          <div className="flex items-center gap-2 font-bold text-[#3B1F5C] dark:text-purple-100">
            <BookOpen className="w-4 h-4 text-[#1F8F89]" />
            Core Principle: The AI Proposes; VoiceGuard Authorises
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
            Customer speech → ASR + Language ID → NLU/LLM strict JSON proposal → Risk-Aware Decision Engine → VoiceGuard Policy Gate (auth state, allow-list, single-use confirmation nonce, ownership check, rate limit) → Mock Bank API + Readback Verification → SHA-256 Hash-Chained Audit Log.
          </p>
        </div>
        <div className="bg-amber-50/70 dark:bg-amber-950/30 border border-amber-300/70 dark:border-amber-800/60 rounded-2xl p-5 shadow-sm space-y-2">
          <div className="flex items-center gap-2 font-bold text-amber-900 dark:text-amber-200">
            <AlertCircle className="w-4 h-4 text-[#E4580B]" />
            Honest Prototype Boundaries (Slide 25)
          </div>
          <p className="text-xs text-amber-900/80 dark:text-amber-200/80 leading-relaxed">
            Uses synthetic SQLite customer data, sample Knowledge Base documents (unless official PDFs are placed in <code className="font-mono">kb/</code>), and simulated OTP verification. No voice biometrics, no Marathi/Bengali claims (Hindi, English, Hinglish only), and no real core banking integration.
          </p>
        </div>
      </section>
    </div>
  )
}
