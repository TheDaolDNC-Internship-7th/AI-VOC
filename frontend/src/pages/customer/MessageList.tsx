import type { ReactNode } from 'react'
import type { Message } from '../../api/types'
import Markdown from '../../components/Markdown'
import { Badge, Icon } from '../../components/ui'
import { hhmm } from '../../lib/format'

// audience: customer = 고객 화면(도구 배지·소요 시간·검색 점수 숨김), company = 업체 상담 현황(전부 표시).
// 화면에서만 숨긴다 — API 응답(trace·sources.score)은 그대로다.
// avatar: 상담원 아바타 (없으면 업체명 첫 글자)
export default function MessageList({ messages, companyName, audience = 'customer', avatar }: { messages: Message[]; companyName: string; audience?: 'customer' | 'company'; avatar?: ReactNode }) {
  const showDebug = audience === 'company'
  return (
    <>
      {messages.map((m) => m.role === 'user' ? (
        <div className="msg user" key={m.id}>
          <div className="bubble">
            {m.image_url && <img className="att" src={m.image_url} alt="첨부 이미지" />}
            {m.content}
          </div>
          <span className="time">{hhmm(m.created_at)}</span>
        </div>
      ) : (
        <div className="msg" key={m.id}>
          {avatar ?? <span className="avatar">{companyName[0]}</span>}
          <div className="msg-col">
            {showDebug && m.trace.length > 0 && (
              <div className="trace" title="에이전트가 이 답변을 위해 호출한 도구">
                {m.trace.map((t, i) => (
                  <Badge key={i} tone={t.ok ? 'blue' : 'err'}>🔧 {t.label}{t.ms ? ` · ${t.ms}ms` : ''}</Badge>
                ))}
                {m.latency_ms != null && <Badge tone="outline">총 {(m.latency_ms / 1000).toFixed(1)}초</Badge>}
              </div>
            )}
            <div className="bubble">
              <Markdown text={m.content} />
              {m.sources.length > 0 && (
                <details className="sources">
                  <summary><Icon name="book" size={13} />근거 매뉴얼 {m.sources.length}건</summary>
                  {m.sources.map((s, i) => (
                    <div className="src" key={i}>
                      {s.image_url && <a href={s.image_url} target="_blank" rel="noreferrer"><img src={s.image_url} alt={s.doc_title} /></a>}
                      <div><b>{s.doc_title}</b>{s.section ? ` › ${s.section}` : ''}{s.page ? ` (p.${s.page})` : ''}{showDebug && <span className="muted"> · 점수 {s.score}</span>}<br />{s.excerpt}</div>
                    </div>
                  ))}
                </details>
              )}
            </div>
          </div>
          <span className="time">{hhmm(m.created_at)}</span>
        </div>
      ))}
    </>
  )
}
