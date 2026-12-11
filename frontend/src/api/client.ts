// 백엔드 API 호출. 프로토타입 인증: 로그인한 사용자 id 를 X-User-Id 헤더로 보낸다 (본 개발에서 토큰으로 교체).
import type { User } from './types'

const KEY = 'voc.user'

export function getUser(): User | null {
  try { return JSON.parse(localStorage.getItem(KEY) || 'null') } catch { return null }
}
export function setUser(u: User | null) {
  if (u) localStorage.setItem(KEY, JSON.stringify(u))
  else localStorage.removeItem(KEY)
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  const u = getUser()
  if (u) headers['X-User-Id'] = String(u.id)
  let payload: BodyInit | undefined
  if (body instanceof FormData) payload = body
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body) }
  const res = await fetch(url, { method, headers, body: payload })
  if (!res.ok) {
    let msg = `요청 실패 (${res.status})`
    try { const j = await res.json(); if (j.detail) msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail) } catch { /* 본문 없음 */ }
    throw new ApiError(res.status, msg)
  }
  return res.json() as Promise<T>
}

/** 답변 스트리밍(?stream=1) 한 줄 — 백엔드 services/streaming.py 와 같은 형식 */
export interface StreamEvent {
  stage?: string                 // 준비 단계 이름 (화면에 그대로 표시)
  delta?: string                 // 답변 글자 조각 (이어 붙인다)
  reset?: boolean                // 지금까지 받은 글자를 지운다
  done?: boolean                 // 마지막 줄: message 또는 error
  message?: unknown
  error?: { status: number; message: string }
}

/** POST 후 NDJSON 응답을 한 줄씩 읽어 onEvent 로 넘기고, 마지막 줄의 message 를 돌려준다.
 *  스트림을 시작하기 전 오류(400·403·429 등)와 마지막 줄의 error 는 ApiError 로 던진다. */
async function postStream<T>(url: string, body: FormData | unknown, onEvent: (ev: StreamEvent) => void, signal?: AbortSignal): Promise<T> {
  const headers: Record<string, string> = {}
  const u = getUser()
  if (u) headers['X-User-Id'] = String(u.id)
  let payload: BodyInit
  if (body instanceof FormData) payload = body
  else { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body ?? {}) }
  const res = await fetch(url + (url.includes('?') ? '&' : '?') + 'stream=1', { method: 'POST', headers, body: payload, signal })
  if (!res.ok || !res.body) {
    let msg = `요청 실패 (${res.status})`
    try { const j = await res.json(); if (j.detail) msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail) } catch { /* 본문 없음 */ }
    throw new ApiError(res.status, msg)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    buf += decoder.decode(value, { stream: !done })
    let nl: number
    while ((nl = buf.indexOf('\n')) >= 0) {           // 덜 받은 줄은 다음 조각과 이어 붙인다
      const line = buf.slice(0, nl).trim()
      buf = buf.slice(nl + 1)
      if (!line) continue
      const ev = JSON.parse(line) as StreamEvent
      if (ev.done) {
        if (ev.error) throw new ApiError(ev.error.status, ev.error.message)
        return ev.message as T
      }
      onEvent(ev)
    }
    if (done) throw new ApiError(0, '답변을 받는 중에 연결이 끊어졌습니다. 다시 시도해 주세요.')
  }
}

export const api = {
  stream: postStream,
  get: <T>(url: string) => request<T>('GET', url),
  post: <T>(url: string, body?: unknown) => request<T>('POST', url, body),
  put: <T>(url: string, body?: unknown) => request<T>('PUT', url, body),
  patch: <T>(url: string, body?: unknown) => request<T>('PATCH', url, body),
  del: <T>(url: string) => request<T>('DELETE', url),
}

export function qs(params: Record<string, string | number | undefined>) {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') p.set(k, String(v))
  const s = p.toString()
  return s ? `?${s}` : ''
}
