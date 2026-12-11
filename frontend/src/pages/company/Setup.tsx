import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { Company } from '../../api/types'
import { Badge, Switch, useToast } from '../../components/ui'
import { COMPANY_STATUS, WEEKDAYS } from '../../lib/format'
import { useCompany } from './useCompany'

// 'AI 상담원이 사용하는 도구'. key 가 있는 것만 실제로 동작(백엔드 agent.TOOL_GROUPS)하고,
// 나머지는 화면 시안이라 '준비 중'으로 보여 준다.
const TOOLS: { key?: string; label: string; desc: string }[] = [
  { key: 'search_manual', label: '매뉴얼 검색', desc: '등록한 지식에서 근거를 찾아 답변합니다.' },
  { key: 'analyze_image', label: '이미지 인식', desc: '고객이 보낸 사진(오류 화면, 파손 부위)을 분석합니다.' },
  { key: 'external_api', label: '외부 API 사용', desc: "'API 등록'의 AS 접수 API로 채팅에서 AS 접수를 대행합니다. 끄면 AS 안내 문구로만 안내합니다." },
  { label: '웹 검색', desc: '매뉴얼에 없는 최신 정보를 웹에서 찾아 답변합니다.' },
  { label: '선택지 제공', desc: '답변 끝에 고객이 고를 수 있는 버튼을 보여 줍니다.' },
]

const SAVE_FIELDS = ['name', 'category', 'description', 'address', 'phone', 'email', 'open_time', 'close_time',
  'closed_days', 'greeting', 'fallback_message', 'persona', 'as_guide', 'tools'] as const
const snapshot = (c: Company) => JSON.stringify(SAVE_FIELDS.map((k) => c[k]))

export default function Setup() {
  const { company, setCompany, reload } = useCompany()
  const [orig, setOrig] = useState('')
  const [saving, setSaving] = useState(false)
  const toast = useToast()
  useEffect(() => { if (company && !orig) setOrig(snapshot(company)) }, [company, orig])
  if (!company) return <div className="state-card"><span className="spinner" />불러오는 중…</div>

  const dirty = !!orig && snapshot(company) !== orig
  const set = (k: keyof Company, v: unknown) => setCompany({ ...company, [k]: v })
  const toggle = (key: string, on: boolean) => set('tools', on ? [...company.tools, key] : company.tools.filter((t) => t !== key))

  const save = async () => {
    if (!company.name?.trim()) { toast('업체명을 입력하세요.', true); return }
    setSaving(true)
    try {
      const body = Object.fromEntries(SAVE_FIELDS.map((k) => [k, company[k]]))
      const next = { ...company, ...(await api.put<Company>('/api/company/me', body)) }
      setCompany(next); setOrig(snapshot(next))
      toast('저장했습니다. 새 상담부터 적용됩니다.')
    } catch (e) { toast((e as Error).message, true) } finally { setSaving(false) }
  }
  const cancel = async () => { await reload(); setOrig(''); toast('저장하지 않은 변경을 되돌렸습니다.') }

  const [statusLabel, statusTone] = COMPANY_STATUS[company.status] ?? [company.status, '']
  return (
    <>
      <div className="page-title">업체 설정<Badge tone={statusTone}>{statusLabel}</Badge></div>
      <div className="page-desc">고객에게 보이는 업체 정보와 AI 상담원의 동작을 설정합니다.</div>

      <div className="stack setup">
          <section className="card">
            <div className="card-title">기본 정보</div>
            <div className="field-grid">
              <label className="fld"><span className="lbl req">업체명</span>
                <input className="input" value={company.name ?? ''} onChange={(e) => set('name', e.target.value)} /></label>
              <label className="fld"><span className="lbl">업종</span>
                <input className="input" value={company.category ?? ''} onChange={(e) => set('category', e.target.value)} />
                <span className="hint">대문 '업체 선택'에서 이 업종으로 묶입니다.</span></label>
              <label className="fld span-2"><span className="lbl">업체 소개</span>
                <textarea className="textarea" value={company.description ?? ''} onChange={(e) => set('description', e.target.value)}
                  placeholder="대문 업체 카드와 AI 상담원의 시스템 프롬프트에 쓰입니다." /></label>
            </div>
          </section>

          <section className="card">
            <div className="card-title">AI 상담원이 사용하는 도구</div>
            <div className="tool-list">
              {TOOLS.map((t) => {
                const on = !!t.key && company.tools.includes(t.key)
                return (
                  <div key={t.label} className={`tool-row ${on ? 'on' : ''} ${t.key ? '' : 'soon'}`}>
                    <div className="grow"><b>{t.label}</b>{!t.key && <Badge>준비 중</Badge>}<div className="small muted">{t.desc}</div>
                      {t.key === 'external_api' && on && !company.as_api?.enabled && (
                        <div className="hint err">켜져 있는 AS 접수 API가 없습니다. 'API 등록'에서 용도를 'AS 접수'로 등록하세요. 그때까지는 AS 안내 문구로 안내합니다.</div>
                      )}</div>
                    <Switch checked={on} disabled={!t.key} label={t.label} onChange={(v) => t.key && toggle(t.key, v)} />
                  </div>
                )
              })}
            </div>
          </section>

          <section className="card">
            <div className="card-title">상담 메시지</div>
            <div className="field-grid one">
              <label className="fld"><span className="lbl">첫 인사 메시지</span>
                <textarea className="textarea" value={company.greeting ?? ''} onChange={(e) => set('greeting', e.target.value)} />
                <span className="hint">고객이 상담을 시작하면 가장 먼저 보이는 메시지</span></label>
              <label className="fld"><span className="lbl">답변할 수 없을 때 안내</span>
                <textarea className="textarea short" value={company.fallback_message ?? ''} onChange={(e) => set('fallback_message', e.target.value)} />
                <span className="hint">등록한 지식에서 근거를 찾지 못했을 때 (추측 답변 방지)</span></label>
              <label className="fld"><span className="lbl">AS 안내</span>
                <textarea className="textarea" value={company.as_guide ?? ''} maxLength={3000} onChange={(e) => set('as_guide', e.target.value)}
                  placeholder={'예:\n- 구입 후 2년 AS 기간 중 무상 수리합니다 (본인 귀책 제외)\n- 2년이 지나면 유상 수리입니다\n- 연락처와 증상(사진 포함)을 메일로 보내 주시면 연락드립니다\n- 문의 전화: 000-0000-0000, 메일: as@example.com'} />
                <span className="hint">고객이 수리·AS·고장·보증을 문의할 때만 AI 상담원이 이 내용으로 안내합니다. 여기 적은 연락처·기준만 말하고, 없는 번호는 지웁니다.</span></label>
              <label className="fld"><span className="lbl">상담 말투·지침</span>
                <textarea className="textarea" value={company.persona ?? ''} onChange={(e) => set('persona', e.target.value)}
                  placeholder='예: "안전 관련 내용은 먼저 강조한다"' /></label>
            </div>
          </section>

          <section className="card">
            <div className="card-title">연락처·상담 시간</div>
            <div className="field-grid">
              <label className="fld"><span className="lbl">대표 전화번호</span><input className="input" value={company.phone ?? ''} onChange={(e) => set('phone', e.target.value)} /></label>
              <label className="fld"><span className="lbl">이메일</span><input className="input" type="email" value={company.email ?? ''} onChange={(e) => set('email', e.target.value)} /></label>
              <label className="fld span-2"><span className="lbl">주소</span><input className="input" value={company.address ?? ''} onChange={(e) => set('address', e.target.value)} /></label>
              <div className="fld"><span className="lbl">상담 시간</span>
                <div className="row">
                  <input className="input" type="time" aria-label="시작 시간" value={company.open_time} onChange={(e) => set('open_time', e.target.value)} /> ~
                  <input className="input" type="time" aria-label="종료 시간" value={company.close_time} onChange={(e) => set('close_time', e.target.value)} />
                </div></div>
              <div className="fld"><span className="lbl">휴무 요일</span>
                <div className="day-chips" role="group" aria-label="휴무 요일">
                  {WEEKDAYS.map((w, i) => {
                    const off = company.closed_days.includes(i)
                    return <button key={w} type="button" aria-pressed={off} className={off ? 'on' : ''}
                      onClick={() => set('closed_days', off ? company.closed_days.filter((d) => d !== i) : [...company.closed_days, i])}>{w}</button>
                  })}
                </div></div>
            </div>
          </section>
        </div>


      <div className="setup-actions">
        {dirty && <span className="muted small">저장하지 않은 변경이 있습니다.</span>}
        <button className="btn ghost" disabled={saving || !dirty} onClick={cancel}>취소</button>
        <button className="btn primary" disabled={saving || !dirty} onClick={save}>{saving ? '저장 중…' : '저장'}</button>
      </div>
    </>
  )
}
