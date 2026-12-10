import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { Company } from '../../api/types'
import { Badge, Icon, Switch, useToast, type IconName } from '../../components/ui'
import { CompanyAvatar } from '../../lib/brand'
import { COMPANY_STATUS, WEEKDAYS } from '../../lib/format'
import { useCompany } from './useCompany'

// 'AI 상담원이 사용하는 도구'. key 가 있는 것만 실제로 동작(백엔드 agent.TOOL_GROUPS)하고,
// 나머지는 화면 시안이라 '준비 중'으로 보여 준다.
const TOOLS: { key?: string; icon: IconName; label: string; desc: string }[] = [
  { key: 'search_manual', icon: 'book', label: '매뉴얼 검색', desc: '등록한 지식에서 근거를 찾아 답변합니다.' },
  { key: 'analyze_image', icon: 'image', label: '이미지 인식', desc: '고객이 보낸 사진(오류 화면, 파손 부위)을 분석합니다.' },
  { icon: 'plug', label: '외부 API 사용', desc: "'API 등록'에 등록한 API로 주문·예약 등을 조회합니다." },
  { icon: 'globe', label: '웹 검색', desc: '매뉴얼에 없는 최신 정보를 웹에서 찾아 답변합니다.' },
  { icon: 'listChecks', label: '선택지 제공', desc: '답변 끝에 고객이 고를 수 있는 버튼을 보여 줍니다.' },
]

const SAVE_FIELDS = ['name', 'category', 'description', 'address', 'phone', 'email', 'open_time', 'close_time',
  'closed_days', 'greeting', 'fallback_message', 'persona', 'tools'] as const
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
  const s = company.stats
  return (
    <>
      <div className="page-title">
        <CompanyAvatar id={company.id} category={company.category} size={44} />
        <div><div className="row">업체 설정<Badge tone={statusTone}>{statusLabel}</Badge></div>
          <div className="page-desc">고객에게 보이는 업체 정보와 AI 상담원의 동작을 설정합니다.</div></div>
      </div>

      {s && (
        <div className="stat-row">
          <div className="stat"><Icon name="book" size={18} /><span>등록 지식</span><b>{s.docs}</b></div>
          <div className="stat"><Icon name="list" size={18} /><span>검색 단위(청크)</span><b>{s.chunks}</b></div>
          <div className="stat"><Icon name="message" size={18} /><span>누적 상담</span><b>{s.conversations}</b></div>
        </div>
      )}

      <div className="setup-grid">
        <div className="stack">
          <section className="card">
            <div className="card-title"><Icon name="store" size={18} />기본 정보</div>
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
            <div className="card-title"><Icon name="bot" size={18} />AI 상담원이 사용하는 도구
              <span className="right muted">{TOOLS.filter((t) => t.key && company.tools.includes(t.key)).length}개 사용 중</span></div>
            <div className="tool-list">
              {TOOLS.map((t) => {
                const on = !!t.key && company.tools.includes(t.key)
                return (
                  <div key={t.label} className={`tool-row ${on ? 'on' : ''} ${t.key ? '' : 'soon'}`}>
                    <span className="tool-ico"><Icon name={t.icon} size={20} /></span>
                    <div className="grow"><b>{t.label}</b>{!t.key && <Badge>준비 중</Badge>}<div className="small muted">{t.desc}</div></div>
                    <Switch checked={on} disabled={!t.key} label={t.label} onChange={(v) => t.key && toggle(t.key, v)} />
                  </div>
                )
              })}
            </div>
          </section>

          <section className="card">
            <div className="card-title"><Icon name="message" size={18} />상담 메시지</div>
            <div className="field-grid one">
              <label className="fld"><span className="lbl">첫 인사 메시지</span>
                <textarea className="textarea" value={company.greeting ?? ''} onChange={(e) => set('greeting', e.target.value)} />
                <span className="hint">고객이 상담을 시작하면 가장 먼저 보이는 메시지</span></label>
              <label className="fld"><span className="lbl">답변할 수 없을 때 안내</span>
                <textarea className="textarea short" value={company.fallback_message ?? ''} onChange={(e) => set('fallback_message', e.target.value)} />
                <span className="hint">등록한 지식에서 근거를 찾지 못했을 때 (추측 답변 방지)</span></label>
              <label className="fld"><span className="lbl">상담 말투·지침</span>
                <textarea className="textarea" value={company.persona ?? ''} onChange={(e) => set('persona', e.target.value)}
                  placeholder='예: "안전 관련 내용은 먼저 강조한다"' /></label>
            </div>
          </section>

          <section className="card">
            <div className="card-title"><Icon name="clock" size={18} />연락처·상담 시간</div>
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

        <aside className="preview card">
          <div className="card-title"><Icon name="sparkles" size={18} />고객 화면 미리보기</div>
          <div className="preview-head"><CompanyAvatar id={company.id} category={company.category} size={32} />
            <div><b>{company.name || '업체명'}</b><div className="small muted">{company.category || '업종'} · AI 상담원</div></div></div>
          <div className="preview-body">
            <div className="msg"><CompanyAvatar id={company.id} category={company.category} size={26} /><div className="bubble">{company.greeting || '(인사 메시지 없음)'}</div></div>
            <div className="msg user"><div className="bubble">매뉴얼에 없는 질문인데요?</div></div>
            <div className="msg"><CompanyAvatar id={company.id} category={company.category} size={26} /><div className="bubble">{company.fallback_message || '(안내 메시지 없음)'}</div></div>
          </div>
          <div className="small muted row"><Icon name="info" size={13} />저장하면 새 상담부터 적용됩니다.</div>
        </aside>
      </div>

      <div className={`save-bar ${dirty ? 'show' : ''}`} role="region" aria-label="저장">
        <Icon name="info" size={16} /><span>저장하지 않은 변경이 있습니다.</span><span className="spacer" />
        <button className="btn ghost" disabled={saving} onClick={cancel}>취소</button>
        <button className="btn primary" disabled={saving} onClick={save}>{saving ? '저장 중…' : '변경 저장'}</button>
      </div>
    </>
  )
}
