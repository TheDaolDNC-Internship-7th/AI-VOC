import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import { AnswerWaiting, useAnswerProgress } from '../../components/AnswerProgress'
import Markdown from '../../components/Markdown'
import PromptBox from '../../components/PromptBox'
import { go } from '../../lib/router'
import type { PublicCompany } from '../../lib/routerAgent'

export interface RouterMsg { id: number; role: 'user' | 'assistant'; text: string; pending?: boolean; choices?: PublicCompany[]; handoff?: PublicCompany; handoffCancelled?: boolean; routeAction?: 'out_of_scope' }
interface RouteResponse { action: 'ask' | 'connect' | 'out_of_scope'; message: string; company: PublicCompany | null; choices: PublicCompany[] }

/** 라우팅 AI가 업체 상담으로 넘길 때, 고객이 처음 말한 문의를 업체 채팅 입력창에 미리 채워 두는 값 */
export default function RouterChat({ companies, messages, setMessages }: {
  companies: PublicCompany[]; messages: RouterMsg[]; setMessages: (f: (m: RouterMsg[]) => RouterMsg[]) => void
}) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [handoffRemaining, setHandoffRemaining] = useState<number | null>(null)
  const [pendingCompany, setPendingCompany] = useState<PublicCompany | null>(null)
  const prog = useAnswerProgress()
  const bodyRef = useRef<HTMLDivElement>(null)
  useEffect(() => { bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight, behavior: 'smooth' }) }, [messages.length, busy])
  useEffect(() => { bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight }) }, [prog.text])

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

  const push = (m: Omit<RouterMsg, 'id'>) => setMessages((list) => [...list, { ...m, id: Date.now() + Math.random() }])

  const send = async (raw?: string) => {
    const t = (raw ?? text).trim()
    if (!t || busy || !companies.length) return
    setText('')
    setBusy(true)
    prog.start()
    push({ role: 'user', text: t })
    const lastOutOfScope = messages.reduce((last, message, index) => message.routeAction === 'out_of_scope' ? index : last, -1)
    const contextMessages = lastOutOfScope >= 0 ? messages.slice(lastOutOfScope + 1) : messages
    const responseId = Date.now() + Math.random()
    setMessages((list) => [...list, { id: responseId, role: 'assistant', text: '', pending: true }])
    try {
      const result = await api.stream<RouteResponse>('/api/public/route', {
        history: [...contextMessages.map(({ role, text }) => ({ role, text })), { role: 'user', text: t }],
      }, prog.onEvent)
      // 모델 스트림이 여러 조각으로 오든 한 번에 오든 상담 화면과 같은 속도로 답변을 표시한다.
      await prog.drain(result.message)
      if (result.action === 'connect' && result.company) {
        setMessages((list) => list.map((message) => message.id === responseId
          ? { ...message, text: result.message, pending: false, handoff: result.company! }
          : message))
        setPendingCompany(result.company)
        setHandoffRemaining(5)
      } else {
        setMessages((list) => list.map((message) => message.id === responseId
          ? { ...message, text: result.message, pending: false, choices: result.choices,
            ...(result.action === 'out_of_scope' ? { routeAction: 'out_of_scope' as const } : {}) }
          : message))
        setBusy(false)
      }
    } catch (e) {
      setMessages((list) => list.map((message) => message.id === responseId
        ? { ...message, text: `서비스 안내 AI에 연결하지 못했습니다. ${(e as Error).message}`, pending: false }
        : message))
      setBusy(false)
    } finally {
      prog.stop()
    }
  }

  const choose = (c: PublicCompany) => { void send(c.name) }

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
    <div className="conv router-chat">
      <header className="conv-head"><b>AI VOC 안내</b></header>
      <div className="conv-body" ref={bodyRef}>
        {messages.map((m, index) => m.pending ? null : m.role === 'user' ? (
          <div key={m.id} className="msg user"><div className="bubble">{m.text}</div></div>
        ) : (
          <div key={m.id} className="msg">
            <div className="msg-col">
              <div className="bubble"><Markdown text={m.text} /></div>
              {m.handoffCancelled && <span className="handoff-cancelled">이동을 취소했습니다</span>}
              {m.choices && m.choices.length > 0 && !messages.slice(index + 1).some((item) => item.role === 'user') && (
                <div className="choices route-choices">
                  {m.choices.map((c) => (
                    <button key={c.id} className="choice route-choice" disabled={busy} onClick={() => choose(c)}>
                      {c.name}
                    </button>
                  ))}
                </div>
              )}
              {m.handoff && pendingCompany?.id === m.handoff.id && handoffRemaining !== null && (
                <div className="handoff" aria-label="상담 연결 대기">
                  <p>{handoffRemaining > 0 ? `${handoffRemaining}초 후 ${m.handoff.name} 상담으로 이동합니다.` : '상담 화면으로 이동합니다.'}</p>
                  <div className="progress"><i /></div>
                  <button className="choice" onClick={() => {
                    setPendingCompany(null)
                    setHandoffRemaining(null)
                    setBusy(false)
                    setMessages((list) => list.map((item) => item.id === m.id
                      ? { ...item, handoff: undefined, handoffCancelled: true }
                      : item))
                  }}>이동 취소</button>
                </div>
              )}
            </div>
          </div>
        ))}
        {busy && !pendingCompany && <AnswerWaiting stage={prog.stage} elapsed={prog.elapsed} text={prog.text} />}
      </div>
      <div className="conv-input">
        <PromptBox value={text} onChange={setText} onSubmit={() => send()} disabled={busy} autoFocus placeholder="브랜드나 제품명을 알려주세요" />
      </div>
    </div>
  )
}
