export type TabKey =
  | 'landing'
  | 'assistant'
  | 'banking'
  | 'security'
  | 'kb'
  | 'history'
  | 'escalations'
  | 'analytics'
  | 'demo'
  | 'evaluation'

export type AuthState =
  | 'UNVERIFIED'
  | 'VERIFICATION_PENDING'
  | 'VERIFIED'
  | 'FAILED'
  | 'SESSION_EXPIRED'
  | 'LOCKED'

export type PipelineStage =
  | 'IDLE'
  | 'LISTENING'
  | 'PROCESSING'
  | 'CLARIFYING'
  | 'AUTHENTICATION'
  | 'AUTHORIZING'
  | 'EXECUTING'
  | 'COMPLETED'
  | 'REJECTED'
  | 'ESCALATED'

export interface CustomerSummary {
  id: string
  full_name: string
  cif_masked: string
  phone_masked: string
  preferred_language: string
  city: string
  segment: string
  is_synthetic: boolean
}

export interface CardInfo {
  card_id: string
  card_last4: string
  card_masked: string
  card_type: string
  network: string
  status: string
  atm_enabled: boolean
  ecom_enabled: boolean
  pos_enabled: boolean
  intl_enabled: boolean
  daily_limit: number
}

export interface RetrievedChunk {
  chunk_id: string
  source: string
  title: string
  text: string
  score: number
  is_sample: boolean
}

export interface PendingAction {
  action_id?: string
  confirmation_nonce?: string
  action_type: string
  card_last4?: string
  block_mode?: string
  channel?: string
  enabled?: boolean
  awaiting?: string
  available_cards?: CardInfo[]
}

export interface AssistantTurnResponse {
  session_id: string
  customer_id: string
  reply_text: string
  detected_language: 'hi' | 'en' | 'hinglish'
  intent: string
  confidence: number
  pipeline_stage: PipelineStage
  auth_state: AuthState
  ttl_remaining_seconds: number
  stepup_remaining_seconds: number
  voiceguard_decision: string
  requires_otp: boolean
  requires_confirmation: boolean
  pending_action?: PendingAction | null
  retrieved_sources: RetrievedChunk[]
  masked_data?: Record<string, any> | null
  escalation_ticket_id?: string | null
  audit_record_id?: number | null
  latency_ms: number
  reasoning?: string | null
}

export interface ChatBubble {
  id: string
  role: 'user' | 'assistant' | 'system'
  text: string
  lang?: string
  intent?: string
  confidence?: number
  stage?: PipelineStage
  voiceguard_decision?: string
  sources?: RetrievedChunk[]
  latency_ms?: number
  timestamp: string
}
