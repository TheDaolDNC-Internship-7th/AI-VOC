import { useEffect, useState } from 'react'
import { api, qs } from '../../api/client'
import { Badge, PageHead, Tabs, useToast } from '../../components/ui'
import { COMPANY_STATUS, fmt, ROLE_LABEL, TOOL_LABEL, ymd } from '../../lib/format'

interface CoRow { id: number; name: string; category: string; phone: string; address: string; status: string; created_at: string; tools: string; docs: number; conversations: number; bookings: number; manager: string }
interface UserRow { id: number; role: string; name: string; email: string; phone: string; status: string; created_at: string; last_login_at: string; company_name: string; conversations: number }

export default function Crm() {
  const [tab, setTab] = useState<'company' | 'user'>('company')
  return (
    <>
      <PageHead crumb="시스템 관리 › CRM" title="CRM (업체·사용자)" desc="플랫폼에 등록한 업체의 가입 승인·이용 정지와 사용자 계정 상태를 관리합니다." />
      <Tabs items={[['company', '업체 관리'], ['user', '사용자 관리']]} value={tab} onChange={setTab} />
      {tab === 'company' ? <Companies /> : <Users />}
    </>
  )
}

function Companies() {
  const [rows, setRows] = useState<CoRow[]>([])
  const [status, setStatus] = useState('')
  const [q, setQ] = useState('')
  const toast = useToast()
  const load = () => api.get<CoRow[]>('/api/admin/companies' + qs({ status, q })).then(setRows)
  useEffect(() => { load() }, [status])
  const change = async (id: number, s: string) => {
    await api.patch(`/api/admin/companies/${id}/status`, { status: s })
    toast('업체 상태를 변경했습니다.'); load()
  }
  return (
    <>
      <div className="filter-box">
        <label>상태<select className="select" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">전체</option><option value="active">운영중</option><option value="pending">승인대기</option><option value="suspended">이용정지</option></select></label>
        <label>업체명<input className="input" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && load()} placeholder="업체명, 업종" /></label>
        <span className="spacer" /><button className="btn primary" onClick={load}>조회</button>
      </div>
      <div className="table-meta">전체 <b>&nbsp;{rows.length}</b>곳</div>
      <table className="tbl">
        <thead><tr><th>번호</th><th>업체명</th><th>업종</th><th>담당자</th><th>연락처</th><th>사용 도구</th><th>지식</th><th>상담</th><th>예약</th><th>등록일</th><th>상태</th><th>관리</th></tr></thead>
        <tbody>{rows.map((r) => {
          const [label, tone] = COMPANY_STATUS[r.status] ?? [r.status, '']
          return (
            <tr key={r.id}>
              <td>{r.id}</td><td className="l"><b>{r.name}</b><div className="small muted">{r.address}</div></td><td>{r.category}</td><td>{r.manager}</td><td>{r.phone}</td>
              <td><div className="row wrap" style={{ justifyContent: 'center', gap: 4 }}>{(JSON.parse(r.tools) as string[]).map((t) => <Badge key={t} tone="outline">{TOOL_LABEL[t] ?? t}</Badge>)}</div></td>
              <td className="num">{r.docs}</td><td className="num">{fmt(r.conversations)}</td><td className="num">{r.bookings}</td><td>{ymd(r.created_at)}</td>
              <td><Badge tone={tone}>{label}</Badge></td>
              <td>
                {r.status === 'pending' && <button className="btn sm primary" onClick={() => change(r.id, 'active')}>승인</button>}
                {r.status === 'active' && <button className="btn sm danger" onClick={() => change(r.id, 'suspended')}>이용정지</button>}
                {r.status === 'suspended' && <button className="btn sm" onClick={() => change(r.id, 'active')}>재개</button>}
              </td>
            </tr>
          )
        })}</tbody>
      </table>
    </>
  )
}

function Users() {
  const [rows, setRows] = useState<UserRow[]>([])
  const [role, setRole] = useState('')
  const [q, setQ] = useState('')
  const toast = useToast()
  const load = () => api.get<UserRow[]>('/api/admin/users' + qs({ role, q })).then(setRows)
  useEffect(() => { load() }, [role])
  const change = async (id: number, s: string) => {
    try { await api.patch(`/api/admin/users/${id}/status`, { status: s }); toast('사용자 상태를 변경했습니다.'); load() } catch (e) { toast((e as Error).message, true) }
  }
  return (
    <>
      <div className="filter-box">
        <label>유형<select className="select" value={role} onChange={(e) => setRole(e.target.value)}><option value="">전체</option><option value="admin">시스템 관리자</option><option value="company">업체</option><option value="customer">고객</option></select></label>
        <label>이름<input className="input" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && load()} placeholder="이름, 이메일" /></label>
        <span className="spacer" /><button className="btn primary" onClick={load}>조회</button>
      </div>
      <div className="table-meta">전체 <b>&nbsp;{rows.length}</b>명</div>
      <table className="tbl">
        <thead><tr><th>번호</th><th>유형</th><th>이름</th><th>이메일</th><th>연락처</th><th>소속 업체</th><th>상담 수</th><th>가입일</th><th>최근 로그인</th><th>상태</th><th>관리</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.id}>
            <td>{r.id}</td><td><Badge tone={r.role === 'admin' ? 'blue' : ''}>{ROLE_LABEL[r.role]}</Badge></td><td>{r.name}</td><td>{r.email}</td><td>{r.phone ?? '-'}</td>
            <td>{r.company_name ?? '-'}</td><td className="num">{r.conversations}</td><td>{ymd(r.created_at)}</td><td>{r.last_login_at ?? '-'}</td>
            <td>{r.status === 'active' ? <Badge tone="ok">정상</Badge> : <Badge tone="err">정지</Badge>}</td>
            <td>{r.role !== 'admin' && (r.status === 'active'
              ? <button className="btn sm danger" onClick={() => change(r.id, 'suspended')}>정지</button>
              : <button className="btn sm" onClick={() => change(r.id, 'active')}>해제</button>)}</td>
          </tr>
        ))}</tbody>
      </table>
    </>
  )
}
