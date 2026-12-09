import { useState } from 'react'
import { api } from '../../api/client'
import type { Company } from '../../api/types'
import { PageHead, useToast } from '../../components/ui'
import { useCompany } from './useCompany'

export default function Settings() {
  const { company, setCompany } = useCompany()
  const [saving, setSaving] = useState(false)
  const toast = useToast()
  if (!company) return <div className="empty">불러오는 중…</div>
  const set = (k: keyof Company, v: unknown) => setCompany({ ...company, [k]: v })
  const toggle = (key: string) => set('tools', company.tools.includes(key) ? company.tools.filter((t) => t !== key) : [...company.tools, key])
  const save = async () => {
    setSaving(true)
    try {
      const { greeting, fallback_message, persona, tools } = company
      setCompany({ ...company, ...(await api.put<Company>('/api/company/me', { greeting, fallback_message, persona, tools })) })
      toast('상담 설정을 저장했습니다. 새 상담부터 적용됩니다.')
    } catch (e) { toast((e as Error).message, true) } finally { setSaving(false) }
  }
  return (
    <>
      <PageHead crumb="업체 관리 › 상담 설정" title="상담 설정" desc="같은 플랫폼이라도 업체마다 인사 메시지, 답변 방식, 쓸 수 있는 도구가 다르게 동작합니다." />
      <div className="grid g-main-side">
        <div className="card">
          <div className="form">
            <div className="fl">디폴트 메시지<br />(인사)</div>
            <div className="fv"><textarea className="textarea" value={company.greeting ?? ''} onChange={(e) => set('greeting', e.target.value)} />
              <div className="hint">고객이 상담을 시작하면 가장 먼저 보이는 메시지</div></div>
            <div className="fl">답변 불가 시<br />안내 메시지</div>
            <div className="fv"><textarea className="textarea" style={{ minHeight: 60 }} value={company.fallback_message ?? ''} onChange={(e) => set('fallback_message', e.target.value)} />
              <div className="hint">매뉴얼에서 근거를 찾지 못했을 때 (환각 방지)</div></div>
            <div className="fl">상담 말투·지침</div>
            <div className="fv"><textarea className="textarea" value={company.persona ?? ''} onChange={(e) => set('persona', e.target.value)} />
              <div className="hint">에이전트 시스템 프롬프트에 들어갑니다. 예: "안전 관련 내용은 먼저 강조한다"</div></div>
            <div className="fl">사용 도구</div>
            <div className="fv stack" style={{ gap: 8 }}>
              <div className="toggle-card on" aria-label="일반 대화: 항상 사용">
                <span><b>일반 대화</b><br /><span className="small muted">업체 지식이 필요 없는 질문에는 검색 도구 없이 바로 답변</span></span>
                <span className="small muted">항상 사용</span>
              </div>
              {company.tool_catalog?.map((t) => (
                <label key={t.key} className={`toggle-card ${company.tools.includes(t.key) ? 'on' : ''}`}>
                  <input type="checkbox" checked={company.tools.includes(t.key)} onChange={() => toggle(t.key)} />
                  <span><b>{t.label}</b><br /><span className="small muted">{t.desc}</span></span>
                </label>
              ))}
              <div className="hint">전문 상담은 매뉴얼 검색(RAG), 이미지가 첨부된 상담은 이미지 인식을 사용합니다.</div>
            </div>
          </div>
          <div className="row mt-16"><span className="spacer" /><button className="btn primary" disabled={saving} onClick={save}>저장</button></div>
        </div>
        <div className="card tint">
          <div className="card-title">고객 화면 미리보기</div>
          <div className="chat-body" style={{ borderRadius: 8, border: '1px solid var(--border)', minHeight: 260 }}>
            <div className="msg"><span className="avatar">{company.name[0]}</span><div className="bubble">{company.greeting || '(인사 메시지 없음)'}</div></div>
            <div className="msg user"><div className="bubble">이건 매뉴얼에 없는 질문인데요?</div></div>
            <div className="msg"><span className="avatar">{company.name[0]}</span><div className="bubble">{company.fallback_message || '(안내 메시지 없음)'}</div></div>
          </div>
        </div>
      </div>
    </>
  )
}
