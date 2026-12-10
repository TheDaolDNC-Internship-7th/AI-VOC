import { useEffect, useRef, useState } from 'react'
import PromptBox from '../../components/PromptBox'
import { Icon } from '../../components/ui'
import { CompanyAvatar, OpenStatus } from '../../lib/brand'
import { go } from '../../lib/router'
import { routeTurn, type PublicCompany } from '../../lib/routerAgent'

export interface RouterMsg { id: number; role: 'user' | 'assistant'; text: string; choices?: PublicCompany[]; handoff?: PublicCompany }

/** 라우팅 AI가 업체 상담으로 넘길 때, 고객이 처음 말한 문의를 업체 채팅 입력창에 미리 채워 두는 값 */
export const handoffKey = (companyId: number) => `voc.handoff.${companyId}`

// 첫 화면 추천 문의 — 시드 업종(가전·치과·통신·의류)에 맞춘 예시
const SUGGESTIONS = ['에어컨이 고장났어요', '스케일링도 건강보험 되나요?', '공유기에 빨간불이 들어와요', '주문한 옷을 반품하고 싶어요']

function BotAvatar() {
  return <span className="bot-avatar" aria-hidden="true"><Icon name="sparkles" size={15} /></span>
}

export default function RouterChat({ companies, messages, setMessages }: {
  companies: PublicCompany[]; messages: RouterMsg[]; setMessages: (f: (m: RouterMsg[]) => RouterMsg[]) => void
}) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const bodyRef = useRef<HTMLDivElement>(null)
  const timers = useRef<number[]>([])
  useEffect(() => () => timers.current.forEach(clearTimeout), [])
  useEffect(() => { bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight, behavior: 'smooth' }) }, [messages.length, busy])

  const later = (ms: number, f: () => void) => { timers.current.push(window.setTimeout(f, ms)) }
  const push = (m: Omit<RouterMsg, 'id'>) => setMessages((list) => [...list, { ...m, id: Date.now() + Math.random() }])

  const connect = (c: PublicCompany, userTexts: string[]) => {
    push({ role: 'assistant', text: `${c.name} AI 상담원을 연결해드리겠습니다.`, handoff: c })
    // 업체 이름만 말한 경우는 넘기지 않고, 실제 문의 내용(처음 말한 것)만 업체 채팅 입력창에 채운다.
    const first = userTexts.find((t) => !t.includes(c.name) && !t.includes(c.name.split(/\s+/)[0])) ?? ''
    if (first) sessionStorage.setItem(handoffKey(c.id), first)
    // 연결이 끝나면 라우팅 대화는 비운다 → 대문으로 돌아오면 첫 화면부터 다시 시작
    later(1600, () => { setBusy(false); setMessages(() => []); go(`/chat/new/${c.id}`) })
  }

  const send = (raw?: string) => {
    const t = (raw ?? text).trim()
    if (!t || busy || !companies.length) return
    setText('')
    setBusy(true)
    push({ role: 'user', text: t })
    const userTexts = [...messages.filter((m) => m.role === 'user').map((m) => m.text), t]
    later(700, () => {
      const r = routeTurn(userTexts, companies)
      if (r.kind === 'connect') connect(r.company, userTexts)
      else { push({ role: 'assistant', text: r.text, choices: r.choices }); setBusy(false) }
    })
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
        <div className="hero-glow" aria-hidden="true"><i /><i /><i /></div>
        <div className="hero-inner">
          <span className="hero-chip"><Icon name="sparkles" size={14} />AI VOC · 업체별 AI 상담원 연결</span>
          <h1>어떤 상품의 <em>문의</em>를 원하시나요?</h1>
          <p className="hero-sub">문의 내용을 말씀하시면 알맞은 업체의 AI 상담원으로 바로 연결해 드려요.</p>
          <div className="hero-input">
            <PromptBox size="lg" value={text} onChange={setText} onSubmit={() => send()} placeholder="예: 에어컨이 고장났어요" autoFocus disabled={!companies.length} />
          </div>
          <div className="suggest" aria-label="추천 문의">
            {SUGGESTIONS.map((s, i) => (
              <button key={s} className="chip" style={{ animationDelay: `${0.25 + i * 0.06}s` }} onClick={() => send(s)}>{s}<Icon name="arrowRight" size={14} /></button>
            ))}
          </div>
          {companies.length > 0 && (
            <section className="featured" aria-label="바로 상담할 수 있는 업체">
              <div className="featured-head"><b>바로 상담할 수 있는 업체</b><span className="muted small">{companies.length}곳 · 업체를 고르면 라우팅 없이 바로 연결</span></div>
              <div className="featured-grid">
                {companies.slice(0, 6).map((c, i) => (
                  <button key={c.id} className="co-card" style={{ animationDelay: `${0.35 + i * 0.05}s` }} onClick={() => go(`/chat/new/${c.id}`)}>
                    <div className="row"><CompanyAvatar id={c.id} category={c.category} size={38} />
                      <div className="co-name"><b>{c.name}</b><span className="small muted">{c.category}</span></div>
                      <Icon name="arrowRight" size={16} /></div>
                    <p className="co-desc">{c.description}</p>
                    <div className="row small"><OpenStatus c={c} />{c.tools.includes('analyze_image') && <span className="feat"><Icon name="image" size={13} />사진 상담</span>}</div>
                  </button>
                ))}
              </div>
            </section>
          )}
        </div>
      </div>
    )
  }
  return (
    <div className="conv">
      <header className="conv-head">
        <BotAvatar />
        <div><b>AI VOC 안내 상담원</b><div className="small muted">문의에 맞는 업체 AI 상담원을 찾아 연결합니다</div></div>
      </header>
      <div className="conv-body" ref={bodyRef}>
        {messages.map((m) => m.role === 'user' ? (
          <div key={m.id} className="msg user"><div className="bubble">{m.text}</div></div>
        ) : (
          <div key={m.id} className="msg">
            <BotAvatar />
            <div className="msg-col">
              <div className="bubble">{m.text}</div>
              {m.choices && m.choices.length > 0 && (
                <div className="choices">
                  {m.choices.map((c) => (
                    <button key={c.id} className="choice-card" disabled={busy} onClick={() => choose(c)}>
                      <CompanyAvatar id={c.id} category={c.category} size={28} />
                      <span><b>{c.name}</b><span className="small muted">{c.category}</span></span>
                    </button>
                  ))}
                </div>
              )}
              {m.handoff && (
                <div className="handoff">
                  <CompanyAvatar id={m.handoff.id} category={m.handoff.category} size={40} />
                  <div className="grow"><b>{m.handoff.name}</b><div className="small muted">AI 상담원 연결 중…</div><div className="progress"><i /></div></div>
                </div>
              )}
            </div>
          </div>
        ))}
        {busy && !messages[messages.length - 1]?.handoff && (
          <div className="msg"><BotAvatar /><div className="bubble typing-dots" aria-label="답변 준비 중"><i /><i /><i /></div></div>
        )}
      </div>
      <div className="conv-input">
        <PromptBox value={text} onChange={setText} onSubmit={() => send()} disabled={busy} autoFocus placeholder="브랜드나 제품명을 알려주세요" />
      </div>
    </div>
  )
}
