import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { Message } from '../../api/types'
import { Badge, PageHead, Tabs, useToast } from '../../components/ui'
import MessageList from '../customer/MessageList'

interface Booking { id: number; slot_at: string; note: string; status: string; customer_name: string; customer_phone: string; created_at: string }
// internal = 업체 사용자·시스템 관리자가 해 본 상담 (고객 상담 아님)
interface Conv { id: number; title: string; customer_name: string; internal: boolean; messages: number; created_at: string; updated_at: string }
const BST: Record<string, [string, string]> = { booked: ['예약', 'blue'], done: ['완료', 'ok'], canceled: ['취소', 'err'] }

export default function Activity() {
  const [tab, setTab] = useState<'booking' | 'chat'>('booking')
  return (
    <>
      <PageHead crumb="업체 관리 › 상담·예약 현황" title="상담·예약 현황" desc="챗봇이 받은 예약과 고객 상담 기록(어떤 도구를 썼는지 포함)을 확인합니다." />
      <Tabs items={[['booking', '예약 현황'], ['chat', '상담 내역']]} value={tab} onChange={setTab} />
      {tab === 'booking' ? <Bookings /> : <Chats />}
    </>
  )
}

function Bookings() {
  const [rows, setRows] = useState<Booking[]>([])
  const toast = useToast()
  const load = () => api.get<Booking[]>('/api/company/bookings').then(setRows)
  useEffect(() => { load() }, [])
  const change = async (id: number, status: string) => { await api.patch(`/api/company/bookings/${id}`, { status }); toast('변경했습니다.'); load() }
  return (
    <>
      <div className="table-meta">전체 <b>&nbsp;{rows.length}</b>건</div>
      <table className="tbl">
        <thead><tr><th>번호</th><th>예약 일시</th><th>고객</th><th>연락처</th><th>내용</th><th>접수 일시</th><th>상태</th><th>관리</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.id}>
            <td>{r.id}</td><td><b>{r.slot_at}</b></td><td>{r.customer_name}</td><td>{r.customer_phone ?? '-'}</td>
            <td className="l ellipsis">{r.note}</td><td>{r.created_at}</td>
            <td><Badge tone={BST[r.status][1]}>{BST[r.status][0]}</Badge></td>
            <td>{r.status === 'booked' && <div className="row" style={{ justifyContent: 'center' }}>
              <button className="btn sm" onClick={() => change(r.id, 'done')}>완료</button>
              <button className="btn sm danger" onClick={() => change(r.id, 'canceled')}>취소</button></div>}</td>
          </tr>
        ))}</tbody>
      </table>
      {!rows.length && <div className="empty">아직 예약이 없습니다. 고객 계정으로 "내일 오후 3시 예약해 주세요" 라고 상담해 보세요.</div>}
    </>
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
