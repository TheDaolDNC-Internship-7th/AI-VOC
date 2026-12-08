import { useState } from 'react'
import { api } from '../../api/client'
import type { Company } from '../../api/types'
import { Badge, PageHead, useToast } from '../../components/ui'
import { COMPANY_STATUS, WEEKDAYS } from '../../lib/format'
import { useCompany } from './useCompany'

const FIELDS: [keyof Company, string, string?][] = [
  ['name', '업체명'], ['category', '업종'], ['description', '업체 소개'], ['address', '주소'],
  ['phone', '대표 전화번호'], ['email', '이메일'],
]

export default function Profile() {
  const { company, setCompany } = useCompany()
  const [saving, setSaving] = useState(false)
  const toast = useToast()
  if (!company) return <div className="empty">불러오는 중…</div>
  const set = (k: keyof Company, v: unknown) => setCompany({ ...company, [k]: v })
  const save = async () => {
    setSaving(true)
    try {
      const { name, category, description, address, phone, email, open_time, close_time, closed_days } = company
      setCompany({ ...company, ...(await api.put<Company>('/api/company/me', { name, category, description, address, phone, email, open_time, close_time, closed_days })) })
      toast('저장했습니다.')
    } catch (e) { toast((e as Error).message, true) } finally { setSaving(false) }
  }
  const [label, tone] = COMPANY_STATUS[company.status] ?? [company.status, '']
  const s = company.stats!
  return (
    <>
      <PageHead crumb="업체 관리 › 업체 기본 정보" title="업체 기본 정보" right={<Badge tone={tone}>{label}</Badge>}
        desc="고객이 업체를 고르는 화면과 상담 챗봇의 시스템 프롬프트에 이 정보가 쓰입니다. 영업시간은 예약 가능 시간 계산에 쓰입니다." />
      <div className="stat-tiles" style={{ marginBottom: 16 }}>
        <div className="stat"><div className="t">등록 지식(문서)</div><div className="v">{s.docs}</div></div>
        <div className="stat"><div className="t">검색 단위(청크)</div><div className="v">{s.chunks}</div></div>
        <div className="stat"><div className="t">누적 상담</div><div className="v">{s.conversations}</div></div>
        <div className="stat"><div className="t">대기 중 예약</div><div className="v">{s.bookings}</div></div>
      </div>
      <div className="card">
        <div className="form">
          {FIELDS.map(([k, label]) => (
            <div key={k} style={{ display: 'contents' }}>
              <div className={`fl ${k === 'name' ? 'req' : ''}`}>{label}</div>
              <div className="fv">{k === 'description'
                ? <textarea className="textarea" style={{ minHeight: 60 }} value={String(company[k] ?? '')} onChange={(e) => set(k, e.target.value)} />
                : <input className="input" value={String(company[k] ?? '')} onChange={(e) => set(k, e.target.value)} />}</div>
            </div>
          ))}
          <div className="fl">영업시간</div>
          <div className="fv row">
            <input className="input" type="time" value={company.open_time} onChange={(e) => set('open_time', e.target.value)} style={{ width: 130 }} /> ~
            <input className="input" type="time" value={company.close_time} onChange={(e) => set('close_time', e.target.value)} style={{ width: 130 }} />
          </div>
          <div className="fl">휴무 요일</div>
          <div className="fv row">
            {WEEKDAYS.map((w, i) => (
              <label key={w} className="row" style={{ marginRight: 10 }}>
                <input type="checkbox" checked={company.closed_days.includes(i)}
                  onChange={(e) => set('closed_days', e.target.checked ? [...company.closed_days, i] : company.closed_days.filter((d) => d !== i))} />{w}
              </label>
            ))}
          </div>
        </div>
        <div className="row mt-16"><span className="spacer" /><button className="btn primary" disabled={saving} onClick={save}>저장</button></div>
      </div>
    </>
  )
}
