export type Role = 'admin' | 'company' | 'customer'

export interface User {
  id: number; role: Role; name: string; email?: string; status: string
  company_id?: number | null; company_name?: string | null
}

export interface TraceItem { tool: string; label: string; args?: Record<string, unknown>; ok: boolean; ms: number; summary?: string }
export interface Source { doc_title: string; score: number; excerpt: string; page?: number | null; section?: string | null; image_url?: string | null }
export interface Message {
  id: number; role: 'user' | 'assistant'; content: string; image_url?: string | null
  trace: TraceItem[]; sources: Source[]; latency_ms?: number | null; created_at: string
}
export interface Company {
  id: number; name: string; category: string; description: string; address: string; phone: string; email?: string
  open_time: string; close_time: string; closed_days: number[]; greeting: string; fallback_message: string
  persona: string; tools: string[]; status: string
  stats?: { docs: number; chunks: number; conversations: number; bookings: number }
  tool_catalog?: { key: string; label: string; desc: string }[]
}
export interface Page<T> { total: number; rows: T[] }
