import { motion } from 'framer-motion'
import { Mic, MicOff, Volume2, Loader2 } from 'lucide-react'

export type OrbState = 'idle' | 'listening' | 'thinking' | 'speaking'

interface Props {
  state: OrbState
  onToggleMic: () => void
  callActive: boolean
}

export function VoiceOrb({ state, onToggleMic, callActive }: Props) {
  const ringColor =
    state === 'listening'
      ? 'from-[#E4580B] to-[#6B3FA0]'
      : state === 'speaking'
      ? 'from-[#1F8F89] to-[#6B3FA0]'
      : state === 'thinking'
      ? 'from-[#6B3FA0] to-[#3B1F5C]'
      : 'from-[#3B1F5C] to-[#6B3FA0]'

  const bars = [0.4, 0.85, 0.55, 1.0, 0.7, 0.9, 0.45]

  return (
    <div className="flex flex-col items-center gap-4 py-2">
      <div className="relative flex items-center justify-center">
        {(state === 'listening' || state === 'speaking') && (
          <motion.div
            className={`absolute w-32 h-32 rounded-full bg-gradient-to-tr ${ringColor} opacity-25 blur-md`}
            animate={{ scale: [1, 1.25, 1], opacity: [0.25, 0.55, 0.25] }}
            transition={{ duration: 1.4, repeat: Infinity }}
          />
        )}

        <motion.button
          type="button"
          onClick={onToggleMic}
          whileTap={{ scale: 0.94 }}
          aria-label={state === 'listening' ? 'Stop listening' : 'Start speaking'}
          className={`relative z-10 w-24 h-24 rounded-full bg-gradient-to-br ${ringColor} text-white shadow-xl flex flex-col items-center justify-center border-4 border-white/25 transition-colors`}
        >
          {state === 'listening' ? (
            <Mic className="w-8 h-8 animate-pulse" />
          ) : state === 'thinking' ? (
            <Loader2 className="w-8 h-8 animate-spin" />
          ) : state === 'speaking' ? (
            <Volume2 className="w-8 h-8" />
          ) : callActive ? (
            <Mic className="w-8 h-8 opacity-90" />
          ) : (
            <MicOff className="w-8 h-8 opacity-80" />
          )}
        </motion.button>
      </div>

      {/* Animated waveform */}
      <div className="flex items-center gap-1.5 h-8" aria-hidden="true">
        {bars.map((amp, i) => (
          <motion.span
            key={i}
            className={`w-1.5 rounded-full ${
              state === 'listening'
                ? 'bg-[#E4580B]'
                : state === 'speaking'
                ? 'bg-[#1F8F89]'
                : 'bg-[#6B3FA0]/50'
            }`}
            animate={
              state === 'listening' || state === 'speaking'
                ? { height: [6, Math.round(amp * 28), 8] }
                : state === 'thinking'
                ? { height: [8, 16, 8] }
                : { height: 6 }
            }
            transition={{
              duration: 0.55 + i * 0.08,
              repeat: state === 'idle' ? 0 : Infinity,
              ease: 'easeInOut',
            }}
          />
        ))}
      </div>

      <span className="text-xs font-semibold uppercase tracking-wider text-[#6B3FA0] dark:text-purple-300">
        {state === 'listening'
          ? 'Listening (Barge-in active)'
          : state === 'thinking'
          ? 'Processing via VoiceGuard...'
          : state === 'speaking'
          ? 'Speaking — Tap Mic to Interrupt'
          : callActive
          ? 'Tap Orb to Speak'
          : 'Call Standby'}
      </span>
    </div>
  )
}
