import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { AsRequest, Message } from '../../api/types'
import { Badge, PageHead, Tabs, useToast } from '../../components/ui'
import { AS_STATUS, fmt } from '../../lib/format'
import MessageList from '../customer/MessageList'

// internal = 업체 사용자·시스템 관리자가 해 본 상담 (고객 상담 아님)
interface Conv { id: number; title: string; customer_name: string; internal: boolean; messages: number; created_at: string; updated_at: string }

export default function Activity() {
  const [tab, setTab] = useState<'as' | 'chat'>('as')
  return (
    <>
      <PageHead crumb="업체 관리 › 상담 현황" title="상담 현황" desc="채팅으로 받은 AS 접수와 고객 상담 기록(어떤 도구를 썼는지 포함)을 확인합니다." />
      <Tabs items={[['as', 'AS 접수 현황'], ['chat', '상담 내역']]} value={tab} onChange={setTab} />
      {tab === 'as' ? <AsRequests /> : <Chats />}
    </>
  )
}

/** AS 접수 현황 (조회 전용). 상태는 업체 시스템이 회신 주소로 알려 온 값이다 (API 등록 › 회신 설정). */
function AsRequests() {
  const [rows, setRows] = useState<AsRequest[]>([])
  const [sel, setSel] = useState<AsRequest | null>(null)
  const toast = useToast()
  useEffect(() => { api.get<AsRequest[]>('/api/company/as-requests').then(setRows).catch((e) => toast((e as Error).message, true)) }, [toast])
  return (
    <div className="grid" style={{ gridTemplateColumns: '3fr 2fr' }}>
      <div>
        <div className="table-meta">전체 <b>&nbsp;{rows.length}</b>건<span className="spacer" /><span className="muted small">고객 개인정보는 업체 API로만 전달되어 여기에는 가린 연락처만 보입니다.</span></div>
        <table className="tbl">
          <thead><tr><th>접수번호</th><th>고객</th><th>제품</th><th>접수 일시</th><th>최근 회신</th><th>상태</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id} className={sel?.id === r.id ? 'sel' : ''} onClick={() => setSel(r)} style={{ cursor: 'pointer' }}>
              <td className="mono">{r.receipt_no}</td>
              <td>{r.customer_name}{r.internal && <>{' '}<Badge tone="outline">내부</Badge></>}</td>
              <td className="l ellipsis" style={{ maxWidth: 160 }}>{r.product ?? '-'}</td>
              <td>{r.created_at.slice(5, 16)}</td>
              <td>{r.history.length > 1 ? r.updated_at.slice(5, 16) : <span className="muted">회신 없음</span>}</td>
              <td><Badge tone={AS_STATUS[r.status]?.[1]}>{AS_STATUS[r.status]?.[0] ?? r.status}</Badge></td>
            </tr>
          ))}</tbody>
        </table>
        {!rows.length && <div className="empty">아직 AS 접수가 없습니다. 'API 등록'에서 AS 접수 API를 켜고 고객 상담에서 [AS 접수하기]를 눌러 보세요.</div>}
      </div>
      <div className="card">
        {!sel ? <div className="empty">왼쪽에서 접수를 선택하세요.</div> : (
          <div className="stack">
            <div className="row" style={{ gap: 8 }}><b className="mono">{sel.receipt_no}</b><Badge tone={AS_STATUS[sel.status]?.[1]}>{AS_STATUS[sel.status]?.[0]}</Badge></div>
            <dl className="as-dl">
              <dt>고객</dt><dd>{sel.customer_name}{sel.contact_masked ? ` · ${sel.contact_masked}` : ''}</dd>
              {sel.product && <><dt>제품·모델</dt><dd>{sel.product}</dd></>}
              {sel.symptom && <><dt>증상</dt><dd>{sel.symptom}</dd></>}
              {sel.result && <><dt>처리 결과</dt><dd>{sel.result}</dd></>}
              {(sel.charge || sel.cost != null) && <><dt>비용</dt><dd>{[sel.charge, sel.cost != null ? `${fmt(sel.cost)}원` : ''].filter(Boolean).join(' · ')}</dd></>}
            </dl>
            <div className="lbl">상태 변경 이력</div>
            <ol className="as-history">
              {[...sel.history].reverse().map((h, i) => (
                <li key={i}><Badge tone={AS_STATUS[h.status]?.[1]}>{AS_STATUS[h.status]?.[0] ?? h.status}</Badge><span className="muted small">{h.at.slice(0, 16)}</span>{h.result && <div className="small">{h.result}</div>}</li>
              ))}
            </ol>
          </div>
        )}
      </div>
    </div>
  )
}

function Chats() {
  const [rows, setRows] = useState<Conv[]>([])
  const [sel, setSel] = useState<number | null>(null)
  const [msgs, setMsgs] = useState<Message[]>([])
  const [hideInternal, setHideInternal] = useState(false)
  useEffect(() => { api.get<Conv[]>('/api/company/conversations').then(setRows) }, [])
  const shown = hideInternal ? rows.filter((r) => !r.internal) : rows
  const internalCount = rows.filter((r) => r.internal).length
  useEffect(() => { if (sel) api.get<Message[]>(`/api/company/conversations/${sel}/messages`).then(setMsgs) }, [sel])
  return (
    <div className="grid" style={{ gridTemplateColumns: '1fr 1fr' }}>
      <div>
        <div className="table-meta">
          전체 <b>&nbsp;{shown.length}</b>건{internalCount > 0 && <span className="muted">&nbsp;(내부 {internalCount}건)</span>}
          <span className="spacer" />
          <label className="row" style={{ gap: 6 }}><input type="checkbox" checked={hideInternal} onChange={(e) => setHideInternal(e.target.checked)} />내부 상담 제외</label>
        </div>
        <table className="tbl">
          <thead><tr><th>고객</th><th>제목</th><th>메시지</th><th>최근</th></tr></thead>
          <tbody>{shown.map((r) => (
            <tr key={r.id} className={sel === r.id ? 'sel' : ''} onClick={() => setSel(r.id)} style={{ cursor: 'pointer' }}>
              <td>{r.customer_name}{r.internal && <>{' '}<Badge tone="outline">내부</Badge></>}</td><td className="l ellipsis" style={{ maxWidth: 220 }}>{r.title}</td><td className="num">{r.messages}</td><td>{r.updated_at.slice(5, 16)}</td>
            </tr>
          ))}</tbody>
        </table>
        {!shown.length && <div className="empty">상담 내역이 없습니다.</div>}
      </div>
      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        {sel ? <div className="chat-body" style={{ maxHeight: 600 }}><MessageList messages={msgs} companyName="챗봇" audience="company" /></div> : <div className="empty">왼쪽에서 상담을 선택하세요.</div>}
      </div>
    </div>
  )
}
