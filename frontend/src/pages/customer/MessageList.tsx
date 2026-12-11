import type { ReactNode } from 'react'
import type { Card, Message } from '../../api/types'
import Markdown from '../../components/Markdown'
import { Badge, Icon } from '../../components/ui'
import { hhmm } from '../../lib/format'

// audience: customer = 고객 화면(도구 배지·소요 시간·검색 점수 숨김), company = 업체 상담 현황(전부 표시).
// 화면에서만 숨긴다 — API 응답(trace·sources.score)은 그대로다.
// avatar: 상담원 아바타 (없으면 업체명 첫 글자)
// dev: 종합 테스트의 개발자 모드 — 에이전트 판단 이력(도구·입력·결과 요약·시간)과 근거 문서(점수)를 펼쳐 보인다.
// onCard: 답변 아래 카드([AS 접수하기]) 버튼을 눌렀을 때. 없으면 버튼이 비활성(상담 현황 등 보기 전용 화면).
export default function MessageList({ messages, companyName, audience = 'customer', avatar, dev = false, onCard }: { messages: Message[]; companyName: string; audience?: 'customer' | 'company'; avatar?: ReactNode; dev?: boolean; onCard?: (c: Card) => void }) {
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
            {m.cards?.map((c, i) => c.type === 'as_intake' && <AsCard key={i} card={c} onClick={onCard && !c.preview ? () => onCard(c) : undefined} />)}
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

/** [AS 접수하기] 카드: 업체 접수 API로 접수를 대신 전달한다 (경로 A). */
function AsCard({ card, onClick }: { card: Card; onClick?: () => void }) {
  const desc = card.preview ? '종합 테스트에서는 카드 모양만 확인할 수 있어요. 실제 접수는 고객 상담에서 열립니다.'
    : card.login_required ? '로그인하면 연락처와 증상을 입력해 업체에 바로 접수할 수 있어요.'
      : '연락처와 증상을 입력하면 업체에 바로 접수해 드려요. 입력한 개인정보는 전달 후 바로 지웁니다.'
  return (
    <div className="msg-card">
      <span className="mc-ico"><Icon name="listChecks" size={18} /></span>
      <div className="mc-text"><b>채팅으로 AS 접수</b><span>{desc}</span></div>
      <button className="btn primary sm" disabled={!onClick} onClick={onClick}>
        {card.login_required ? '로그인하고 접수' : 'AS 접수하기'}
      </button>
    </div>
  )
}
