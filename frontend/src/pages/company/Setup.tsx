import { useState } from 'react'
import { api } from '../../api/client'
import type { Company } from '../../api/types'
import { useToast } from '../../components/ui'
import { WEEKDAYS } from '../../lib/format'
import { useCompany } from './useCompany'

// 'AI 상담원이 사용 중인 도구' 타일. key 가 있는 것만 실제로 동작(백엔드 agent.TOOL_GROUPS)하고,
// 나머지는 화면 시안이라 '준비 중'으로 보여 준다.
const TOOL_TILES: { key?: string; label: string; desc: string }[] = [
  { key: 'search_manual', label: '매뉴얼 검색', desc: '등록한 지식에서 근거를 찾아 답변' },
  { key: 'analyze_image', label: '이미지 인식', desc: '고객이 보낸 사진을 분석' },
  { label: '외부 API 사용', desc: "'API 등록'에 등록한 API 호출" },
  { label: '웹 검색', desc: '최신 정보를 웹에서 찾아 답변' },
  { label: '선택지 제공', desc: '답변 끝에 고를 수 있는 버튼 제시' },
]

const SAVE_FIELDS = ['name', 'category', 'description', 'address', 'phone', 'email', 'open_time', 'close_time',
  'closed_days', 'greeting', 'fallback_message', 'persona', 'tools'] as const

export default function Setup() {
  const { company, setCompany, reload } = useCompany()
  const [saving, setSaving] = useState(false)
  const [more, setMore] = useState(false)
  const toast = useToast()
  if (!company) return <div className="empty">불러오는 중…</div>
  const set = (k: keyof Company, v: unknown) => setCompany({ ...company, [k]: v })
  const toggle = (key: string) => set('tools', company.tools.includes(key) ? company.tools.filter((t) => t !== key) : [...company.tools, key])

  const save = async () => {
    setSaving(true)
    try {
      const body = Object.fromEntries(SAVE_FIELDS.map((k) => [k, company[k]]))
      setCompany({ ...company, ...(await api.put<Company>('/api/company/me', body)) })
      toast('저장했습니다. 새 상담부터 적용됩니다.')
    } catch (e) { toast((e as Error).message, true) } finally { setSaving(false) }
  }
  const cancel = () => { reload(); toast('저장하지 않은 변경을 되돌렸습니다.') }

  return (
    <div className="setup">
      <div className="setup-actions">
        <button className="btn-pill primary" disabled={saving} onClick={save}>저장</button>
        <button className="btn-pill" disabled={saving} onClick={cancel}>취소</button>
      </div>

      <input className="field" aria-label="업체명" placeholder="업체명" value={company.name ?? ''} onChange={(e) => set('name', e.target.value)} />
      <textarea className="field area" aria-label="업체 소개" placeholder="업체 소개 — 대문 화면의 업체 목록과 AI 상담원의 시스템 프롬프트에 쓰입니다"
        value={company.description ?? ''} onChange={(e) => set('description', e.target.value)} />

      <h3 className="setup-h">AI 상담원이 사용 중인 도구</h3>
      <div className="tool-tiles">
        {TOOL_TILES.map((t) => {
          const on = !!t.key && company.tools.includes(t.key)
          return (
            <button key={t.label} className={`tool-tile ${on ? 'on' : ''}`} disabled={!t.key} aria-pressed={on}
              title={t.key ? (on ? '사용 중 — 누르면 끔' : '꺼짐 — 누르면 사용') : '준비 중인 기능입니다'}
              onClick={() => t.key && toggle(t.key)}>
              <b>{t.label}</b>
              <span className="small">{t.key ? (on ? '사용 중' : '사용 안 함') : '준비 중'}</span>
              <span className="small muted">{t.desc}</span>
            </button>
          )
        })}
      </div>

      <button className="more-toggle" aria-expanded={more} onClick={() => setMore(!more)}>
        {more ? '▴' : '▾'} 상담 메시지·업체 정보 더 보기
      </button>
      {more && (
        <div className="form mt-8">
          <div className="fl">첫 인사 메시지</div>
          <div className="fv"><textarea className="textarea" value={company.greeting ?? ''} onChange={(e) => set('greeting', e.target.value)} />
            <div className="hint">고객이 상담을 시작하면 가장 먼저 보이는 메시지</div></div>
          <div className="fl">답변 불가 시 안내</div>
          <div className="fv"><textarea className="textarea" style={{ minHeight: 60 }} value={company.fallback_message ?? ''} onChange={(e) => set('fallback_message', e.target.value)} />
            <div className="hint">등록한 지식에서 근거를 찾지 못했을 때</div></div>
          <div className="fl">상담 말투·지침</div>
          <div className="fv"><textarea className="textarea" value={company.persona ?? ''} onChange={(e) => set('persona', e.target.value)} /></div>
          <div className="fl">업종</div>
          <div className="fv"><input className="input" value={company.category ?? ''} onChange={(e) => set('category', e.target.value)} />
            <div className="hint">대문 화면 '업체 선택'에서 이 업종으로 묶입니다</div></div>
          <div className="fl">대표 전화번호</div>
          <div className="fv"><input className="input" value={company.phone ?? ''} onChange={(e) => set('phone', e.target.value)} /></div>
          <div className="fl">이메일</div>
          <div className="fv"><input className="input" value={company.email ?? ''} onChange={(e) => set('email', e.target.value)} /></div>
          <div className="fl">주소</div>
          <div className="fv"><input className="input" value={company.address ?? ''} onChange={(e) => set('address', e.target.value)} /></div>
          <div className="fl">상담 시간</div>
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
      )}
    </div>
  )
}
