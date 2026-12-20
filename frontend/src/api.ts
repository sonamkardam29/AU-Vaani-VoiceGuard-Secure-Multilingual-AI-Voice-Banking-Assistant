const BASE = ''

async function req<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options?.headers || {}) },
    ...options,
  })
  if (!res.ok) {
    let msg = `HTTP ${res.status}`
    try {
      const data = await res.json()
      msg = data.detail || data.message || msg
    } catch {
      // ignore
    }
    throw new Error(msg)
  }
  return res.json()
}

export const api = {
  health: () => req<any>('/api/health'),
  customers: () => req<{ customers: any[]; data_label: string }>('/api/banking/customers'),
  customerOverview: (cid: string) => req<any>(`/api/banking/customer/${cid}`),
  fdRates: () => req<any>('/api/banking/fd-rates'),
  simulateFailure: (fail: boolean) =>
    req<any>('/api/banking/simulate-failure', {
      method: 'POST',
      body: JSON.stringify({ fail_next_banking_call: fail }),
    }),
  resetDemo: () => req<any>('/api/banking/reset-demo', { method: 'POST' }),

  createSession: (customer_id = 'C001', preferred_language = 'auto') =>
    req<any>('/api/assistant/session', {
      method: 'POST',
      body: JSON.stringify({ customer_id, preferred_language }),
    }),
  getSession: (sid: string) => req<any>(`/api/assistant/session/${sid}`),
  sendMessage: (session_id: string, text: string) =>
    req<any>('/api/assistant/message', {
      method: 'POST',
      body: JSON.stringify({ session_id, text }),
    }),
  requestOtp: (session_id: string, customer_id: string) =>
    req<any>('/api/assistant/request-otp', {
      method: 'POST',
      body: JSON.stringify({ session_id, customer_id }),
    }),
  verifyOtp: (session_id: string, otp_code: string) =>
    req<any>('/api/assistant/verify-otp', {
      method: 'POST',
      body: JSON.stringify({ session_id, otp_code }),
    }),
  confirmAction: (payload: {
    session_id: string
    action_id?: string
    confirmed: boolean
    card_last4?: string
    block_mode?: string
  }) =>
    req<any>('/api/assistant/confirm-action', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  expireSession: (sid: string) =>
    req<any>(`/api/voiceguard/sessions/${sid}/expire`, { method: 'POST' }),
  history: () => req<{ sessions: any[] }>('/api/assistant/history'),

  voiceguardAudit: () => req<any>('/api/voiceguard/audit'),
  voiceguardPolicies: () => req<any>('/api/voiceguard/policies'),
  verifyAuditIntegrity: () => req<any>('/api/voiceguard/verify-integrity'),

  ragSources: () => req<any>('/api/rag/sources'),
  ragQuery: (query: string, top_k = 3) =>
    req<any>('/api/rag/query', {
      method: 'POST',
      body: JSON.stringify({ query, top_k }),
    }),

  escalations: () => req<{ tickets: any[] }>('/api/escalations'),
  resolveEscalation: (ticket_id: string, status: string, agent_notes: string) =>
    req<any>(`/api/escalations/${ticket_id}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ status, agent_notes }),
    }),

  analytics: () => req<any>('/api/analytics/overview'),
  voiceCapabilities: () => req<any>('/api/voice/capabilities'),
  benchmarkResults: () => req<any>('/api/benchmark/results'),
}
