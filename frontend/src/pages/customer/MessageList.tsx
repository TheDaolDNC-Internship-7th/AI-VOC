import type { ReactNode } from 'react'
import type { Message } from '../../api/types'
import Markdown from '../../components/Markdown'
import { Badge, Icon } from '../../components/ui'
import { hhmm } from '../../lib/format'

// audience: customer = 고객 화면(도구 배지·소요 시간·검색 점수 숨김), company = 업체 상담 현황(전부 표시).
// 화면에서만 숨긴다 — API 응답(trace·sources.score)은 그대로다.
// avatar: 상담원 아바타 (없으면 업체명 첫 글자)
// dev: 종합 테스트의 개발자 모드 — 에이전트 판단 이력(도구·입력·결과 요약·시간)과 근거 문서(점수)를 펼쳐 보인다.
export default function MessageList({ messages, companyName, audience = 'customer', avatar, dev = false }: { messages: Message[]; companyName: string; audience?: 'customer' | 'company'; avatar?: ReactNode; dev?: boolean }) {
  const showDebug = audience === 'company' || dev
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
            {!dev && showDebug && m.trace.length > 0 && (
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
                <details className="sources" open={dev || undefined}>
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
            {dev && m.id !== 0 && <TracePanel m={m} />}
          </div>
          <span className="time">{hhmm(m.created_at)}</span>
        </div>
      ))}
    </>
  )
}

/** 개발자 모드: 에이전트가 이 답변을 위해 내린 판단을 순서대로 보여 준다. */
function TracePanel({ m }: { m: Message }) {
  return (
    <div className="trace-panel">
      <div className="trace-head">에이전트 판단 이력{m.latency_ms != null && <span className="muted"> · 총 {(m.latency_ms / 1000).toFixed(1)}초</span>}</div>
      {m.trace.length === 0 && <div className="muted">기록된 판단이 없습니다.</div>}
      <ol>
        {m.trace.map((t, i) => (
          <li key={i} className={t.ok ? '' : 'fail'}>
            <div><b>{t.label}</b> <code>{t.tool}</code>{t.ms ? <span className="muted"> · {t.ms}ms</span> : null}{!t.ok && <span className="fail-tag">실패</span>}</div>
            {t.args && Object.keys(t.args).length > 0 && <div className="kv"><span>입력</span><code>{JSON.stringify(t.args, null, 0)}</code></div>}
            {t.summary && <div className="kv"><span>결과</span><span>{t.summary}</span></div>}
          </li>
        ))}
      </ol>
      <div className="muted">근거 문서 {m.sources.length}건{m.sources.length > 0 && ` · 최고 점수 ${Math.max(...m.sources.map((s) => s.score))}`}</div>
    </div>
  )
}
