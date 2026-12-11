export type Role = 'admin' | 'company' | 'customer'

export interface User {
  id: number; role: Role; name: string; email?: string; status: string
  company_id?: number | null; company_name?: string | null
}

export interface TraceItem { tool: string; label: string; args?: Record<string, unknown>; ok: boolean; ms: number; summary?: string }
export interface Source { doc_title: string; score: number; excerpt: string; page?: number | null; section?: string | null; image_url?: string | null }
/** 답변 아래 카드. as_intake = [AS 접수하기] (login_required: 비회원 → 로그인 안내, preview: 업체 종합 테스트) */
export interface Card { type: 'as_intake'; api_name: string; login_required?: boolean; preview?: boolean }
export interface Message {
  id: number; role: 'user' | 'assistant'; content: string; image_url?: string | null
  trace: TraceItem[]; sources: Source[]; cards?: Card[]; latency_ms?: number | null; created_at: string
}
/** AS 접수 기록 (개인정보 없음: 연락처는 가린 값) */
export interface AsRequest {
  id: number; company_id: number; company_name: string; conversation_id: number | null; receipt_no: string
  status: 'received' | 'in_progress' | 'done' | 'canceled'; status_label: string; product: string | null; symptom: string | null
  contact_masked: string | null; result: string | null; charge: string | null; cost: number | null
  history: { status: string; at: string; result?: string }[]; customer_seen: boolean; created_at: string; updated_at: string
  customer_name?: string; internal?: boolean
}
export interface Company {
  id: number; name: string; category: string; description: string; address: string; phone: string; email?: string
  open_time: string; close_time: string; closed_days: number[]; greeting: string; fallback_message: string
  persona: string; as_guide?: string | null; tools: string[]; status: string
  stats?: { docs: number; chunks: number; conversations: number; bookings: number; as_requests?: number }
  as_api?: { id: number; name: string; enabled: boolean } | null
  tool_catalog?: { key: string; label: string; desc: string }[]
}
export interface Page<T> { total: number; rows: T[] }
