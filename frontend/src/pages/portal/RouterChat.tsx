import { useEffect, useRef, useState } from 'react'
import PromptBox from '../../components/PromptBox'
import { go } from '../../lib/router'
import { routeTurn, type PublicCompany } from '../../lib/routerAgent'

export interface RouterMsg { id: number; role: 'user' | 'assistant'; text: string; choices?: PublicCompany[]; connecting?: boolean }

/** 라우팅 AI가 업체 상담으로 넘길 때, 고객이 처음 말한 문의를 업체 채팅 입력창에 미리 채워 두는 값 */
export const handoffKey = (companyId: number) => `voc.handoff.${companyId}`

export default function RouterChat({ companies, messages, setMessages }: {
  companies: PublicCompany[]; messages: RouterMsg[]; setMessages: (f: (m: RouterMsg[]) => RouterMsg[]) => void
}) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const bodyRef = useRef<HTMLDivElement>(null)
  const timers = useRef<number[]>([])
  useEffect(() => () => timers.current.forEach(clearTimeout), [])
  useEffect(() => { bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight }) }, [messages.length])

  const later = (ms: number, f: () => void) => { timers.current.push(window.setTimeout(f, ms)) }
  const push = (m: Omit<RouterMsg, 'id'>) => setMessages((list) => [...list, { ...m, id: Date.now() + Math.random() }])

  const connect = (c: PublicCompany, userTexts: string[]) => {
    push({ role: 'assistant', text: `${c.name} AI 상담원을 연결해드리겠습니다…`, connecting: true })
    // 업체 이름만 말한 경우는 넘기지 않고, 실제 문의 내용(처음 말한 것)만 업체 채팅 입력창에 채운다.
    const first = userTexts.find((t) => !t.includes(c.name)) ?? ''
    if (first) sessionStorage.setItem(handoffKey(c.id), first)
    // 연결이 끝나면 라우팅 대화는 비운다 → 대문으로 돌아오면 첫 화면부터 다시 시작
    later(1200, () => { setBusy(false); setMessages(() => []); go(`/chat/new/${c.id}`) })
  }

  const send = (raw?: string) => {
    const t = (raw ?? text).trim()
    if (!t || busy || !companies.length) return
    setText('')
    setBusy(true)
    push({ role: 'user', text: t })
    const userTexts = [...messages.filter((m) => m.role === 'user').map((m) => m.text), t]
    later(500, () => {
      const r = routeTurn(userTexts, companies)
      if (r.kind === 'connect') connect(r.company, userTexts)
      else { push({ role: 'assistant', text: r.text, choices: r.choices }); setBusy(false) }
    })
  }

  const choose = (c: PublicCompany) => {
    if (busy) return
    setBusy(true)
    push({ role: 'user', text: c.name })
    later(300, () => connect(c, messages.filter((m) => m.role === 'user').map((m) => m.text)))
  }

  if (!messages.length) {
    return (
      <div className="hero">
        <div className="hero-brand">AI VOC</div>
        <h1>어떤 상품의 문의를 원하시나요?</h1>
        <div className="hero-input">
          <PromptBox value={text} onChange={setText} onSubmit={() => send()} placeholder="에어컨이 고장났어요" autoFocus disabled={!companies.length} />
          <div className="hero-hint">문의 내용을 말씀하시면 알맞은 업체의 AI 상담원으로 연결해 드립니다.</div>
        </div>
      </div>
    )
  }
  return (
    <div className="conv">
      <div className="conv-brand">AI VOC</div>
      <div className="conv-body" ref={bodyRef}>
        {messages.map((m) => (
          <div key={m.id} className={`line ${m.role}`}>
            <div className={`text ${m.connecting ? 'connecting' : ''}`}>{m.text}</div>
            {m.choices && m.choices.length > 0 && (
              <div className="choices">
                {m.choices.map((c) => <button key={c.id} className="choice" disabled={busy} onClick={() => choose(c)}>{c.name}<span className="muted"> · {c.category}</span></button>)}
              </div>
            )}
          </div>
        ))}
        {busy && !messages[messages.length - 1]?.connecting && <div className="line assistant"><div className="text typing">확인하는 중</div></div>}
      </div>
      <div className="conv-input">
        <PromptBox value={text} onChange={setText} onSubmit={() => send()} disabled={busy} autoFocus />
      </div>
    </div>
  )
}
