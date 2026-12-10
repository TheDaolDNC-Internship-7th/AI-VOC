import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import PromptBox from '../../components/PromptBox'
import { go } from '../../lib/router'
import type { PublicCompany } from '../../lib/routerAgent'

export interface RouterMsg { id: number; role: 'user' | 'assistant'; text: string; choices?: PublicCompany[]; handoff?: PublicCompany; routeAction?: 'out_of_scope' }
interface RouteResponse { action: 'ask' | 'connect' | 'out_of_scope'; message: string; company: PublicCompany | null; choices: PublicCompany[] }

/** 라우팅 AI가 업체 상담으로 넘길 때, 고객이 처음 말한 문의를 업체 채팅 입력창에 미리 채워 두는 값 */
export const handoffKey = (companyId: number) => `voc.handoff.${companyId}`

export default function RouterChat({ companies, messages, setMessages }: {
  companies: PublicCompany[]; messages: RouterMsg[]; setMessages: (f: (m: RouterMsg[]) => RouterMsg[]) => void
}) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [handoffRemaining, setHandoffRemaining] = useState<number | null>(null)
  const [pendingCompany, setPendingCompany] = useState<PublicCompany | null>(null)
  const bodyRef = useRef<HTMLDivElement>(null)
  const timers = useRef<number[]>([])
  useEffect(() => () => timers.current.forEach(clearTimeout), [])
  useEffect(() => { bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight, behavior: 'smooth' }) }, [messages.length, busy])

  useEffect(() => {
    if (!pendingCompany || handoffRemaining === null) return
    if (handoffRemaining <= 0) {
      setBusy(false)
      setMessages(() => [])
      go(`/chat/new/${pendingCompany.id}`)
      return
    }
    const timer = window.setTimeout(() => setHandoffRemaining((n) => n === null ? null : n - 1), 1000)
    return () => window.clearTimeout(timer)
  }, [handoffRemaining, pendingCompany, setMessages])

  const later = (ms: number, f: () => void) => { timers.current.push(window.setTimeout(f, ms)) }
  const push = (m: Omit<RouterMsg, 'id'>) => setMessages((list) => [...list, { ...m, id: Date.now() + Math.random() }])

  const connect = (c: PublicCompany, userTexts: string[], message = `${c.name} AI 상담원으로 안내해드릴게요.`) => {
    push({ role: 'assistant', text: message, handoff: c })
    // 업체 이름만 말한 경우는 넘기지 않고, 실제 문의 내용(처음 말한 것)만 업체 채팅 입력창에 채운다.
    const first = userTexts.find((t) => !t.includes(c.name) && !t.includes(c.name.split(/\s+/)[0])) ?? ''
    if (first) sessionStorage.setItem(handoffKey(c.id), first)
    setPendingCompany(c)
    setHandoffRemaining(5)
  }

  const send = async (raw?: string) => {
    const t = (raw ?? text).trim()
    if (!t || busy || !companies.length) return
    setText('')
    setBusy(true)
    push({ role: 'user', text: t })
    const userTexts = [...messages.filter((m) => m.role === 'user').map((m) => m.text), t]
    const lastOutOfScope = messages.reduce((last, message, index) => message.routeAction === 'out_of_scope' ? index : last, -1)
    const contextMessages = lastOutOfScope >= 0 ? messages.slice(lastOutOfScope + 1) : messages
    try {
      const result = await api.post<RouteResponse>('/api/public/route', {
        history: [...contextMessages.map(({ role, text }) => ({ role, text })), { role: 'user', text: t }],
      })
      if (result.action === 'connect' && result.company) {
        connect(result.company, userTexts, result.message)
      } else {
        push({ role: 'assistant', text: result.message, choices: result.choices,
          ...(result.action === 'out_of_scope' ? { routeAction: 'out_of_scope' as const } : {}) })
        setBusy(false)
      }
    } catch (e) {
      push({ role: 'assistant', text: `서비스 안내 AI에 연결하지 못했습니다. ${(e as Error).message}` })
      setBusy(false)
    }
  }

  const choose = (c: PublicCompany) => {
    if (busy) return
    setBusy(true)
    push({ role: 'user', text: c.name })
    later(400, () => connect(c, messages.filter((m) => m.role === 'user').map((m) => m.text)))
  }

  if (!messages.length) {
    return (
      <div className="hero">
        <h1>필요한 서비스를 입력해주세요</h1>
        <p className="hero-sub">문의 내용을 듣고 알맞은 업체의 AI 상담원을 안내해 드립니다.</p>
        <div className="hero-input">
          <PromptBox size="lg" value={text} onChange={setText} onSubmit={() => send()} placeholder="예: 세탁기 배수 오류가 났어요" autoFocus disabled={!companies.length} />
        </div>
      </div>
    )
  }
  return (
    <div className="conv">
      <header className="conv-head"><b>AI VOC 안내</b></header>
      <div className="conv-body" ref={bodyRef}>
        {messages.map((m) => m.role === 'user' ? (
          <div key={m.id} className="msg user"><div className="bubble">{m.text}</div></div>
        ) : (
          <div key={m.id} className="msg">
            <div className="msg-col">
              <div className="bubble">{m.text}</div>
              {m.choices && m.choices.length > 0 && (
                <div className="choices">
                  {m.choices.map((c) => (
                    <button key={c.id} className="choice" disabled={busy} onClick={() => choose(c)}>{c.name}</button>
                  ))}
                </div>
              )}
              {m.handoff && pendingCompany?.id === m.handoff.id && handoffRemaining !== null && (
                <div className="handoff" aria-label="상담 연결 대기">
                  <p>{handoffRemaining > 0 ? `${handoffRemaining}초 후 ${m.handoff.name} 상담으로 이동합니다.` : '상담 화면으로 이동합니다.'}</p>
                  <div className="progress"><i /></div>
                  <button className="choice" onClick={() => {
                    sessionStorage.removeItem(handoffKey(m.handoff!.id))
                    setPendingCompany(null)
                    setHandoffRemaining(null)
                    setBusy(false)
                    setMessages((list) => list.map((item) => item.id === m.id
                      ? { ...item, handoff: undefined, text: '연결을 취소했어요. 업체를 선택하거나 문의를 더 남겨주세요.' }
                      : item))
                  }}>이동 취소</button>
                </div>
              )}
            </div>
          </div>
        ))}
        {busy && !messages[messages.length - 1]?.handoff && (
          <div className="msg"><div className="bubble typing-dots" aria-label="답변 준비 중"><i /><i /><i /></div></div>
        )}
      </div>
      <div className="conv-input">
        <PromptBox value={text} onChange={setText} onSubmit={() => send()} disabled={busy} autoFocus placeholder="브랜드나 제품명을 알려주세요" />
      </div>
    </div>
  )
}
