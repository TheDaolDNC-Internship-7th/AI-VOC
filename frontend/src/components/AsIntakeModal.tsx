import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { AsRequest, Message } from '../api/types'
import Markdown from './Markdown'
import { Icon, Modal } from './ui'

interface Field { key: string; label: string; personal: boolean; type: string; required: boolean; value: string; member: string }
interface Form {
  company: { id: number; name: string }; api_name: string; fields: Field[]; photo_max_mb: number
  consent: { recipient: string; items: string[]; purpose: string; retention: string }
}
type Result = { ok: true; request: AsRequest; message: Message } | { ok: false; error: string; guide: string }

/** AS 접수 팝업 (경로 A). 제품·증상만 대화에서 미리 채우고, 이름·연락처·주소는 고객이 직접 입력한다(회원 정보 불러오기는 선택).
 *  입력값은 서버가 업체 API로 전달한 뒤 바로 버린다. 실패하면 입력을 지우고 업체 안내 문구를 보여 준다. */
export default function AsIntakeModal({ convId, onClose, onDone }: { convId: number; onClose: () => void; onDone: (r: AsRequest) => void }) {
  const [form, setForm] = useState<Form | null>(null)
  const [loadErr, setLoadErr] = useState('')
  const [values, setValues] = useState<Record<string, string>>({})
  const [photo, setPhoto] = useState<File | null>(null)
  const [agree, setAgree] = useState(false)
  const [useMember, setUseMember] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [result, setResult] = useState<Result | null>(null)
  const [round, setRound] = useState(0)   // [다시 시도]: 팝업 내용을 처음부터 다시 연다

  useEffect(() => {
    setForm(null); setLoadErr(''); setResult(null); setAgree(false); setUseMember(false); setPhoto(null); setErr('')
    api.get<Form>(`/api/customer/conversations/${convId}/as-intake`).then((f) => {
      setForm(f); setValues(Object.fromEntries(f.fields.filter((x) => x.key !== 'photo').map((x) => [x.key, x.value])))
    }).catch((e) => setLoadErr((e as Error).message))
  }, [convId, round])

  const set = (k: string, v: string) => setValues((s) => ({ ...s, [k]: v }))
  const fillMember = (on: boolean) => {
    setUseMember(on)
    if (!form) return
    for (const f of form.fields) if (f.member) set(f.key, on ? f.member : '')
  }
  const hasMember = !!form?.fields.some((f) => f.member)

  const submit = async () => {
    if (!form) return
    const miss = form.fields.find((f) => f.required && (f.key === 'photo' ? !photo : !values[f.key]?.trim()))
    if (miss) { setErr(`${miss.label} 항목을 입력하세요.`); return }
    if (!agree) { setErr('개인정보 제3자 제공에 동의해야 접수할 수 있습니다.'); return }
    if (photo && photo.size > form.photo_max_mb * 2 ** 20) { setErr(`사진은 ${form.photo_max_mb}MB까지 첨부할 수 있습니다.`); return }
    const fd = new FormData()
    fd.append('values', JSON.stringify(values))
    fd.append('consent', 'true')
    if (photo) fd.append('photo', photo)
    setBusy(true); setErr('')
    try {
      const r = await api.post<Result>(`/api/customer/conversations/${convId}/as-intake`, fd)
      setResult(r)
      setValues({}); setPhoto(null)   // 성공·실패 모두 화면에서도 입력값을 지운다
      if (r.ok) onDone(r.request)
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  const title = <span className="row" style={{ gap: 8 }}><Icon name="listChecks" size={18} />AS 접수{form ? ` · ${form.company.name}` : ''}</span>
  return (
    <Modal title={title} onClose={onClose} width={560}>
      {loadErr && <div className="notice"><Icon name="info" size={16} />{loadErr}</div>}
      {!form && !loadErr && <div className="state-card"><span className="spinner" />대화 내용을 정리하는 중…</div>}

      {result?.ok && (
        <div className="as-done">
          <Icon name="check" size={28} />
          <b>접수되었습니다</b>
          <div>접수번호 <b className="mono">{result.request.receipt_no}</b></div>
          <span className="muted small">업체가 처리 결과를 알려 오면 메뉴의 'AS 접수'에 표시됩니다.</span>
          <button className="btn primary" onClick={onClose}>확인</button>
        </div>
      )}
      {result && !result.ok && (
        <div className="stack">
          <div className="notice"><Icon name="info" size={16} /><span>접수하지 못했습니다. {result.error}<br />입력하신 내용은 지웠습니다.</span></div>
          {result.guide && <div className="as-guide"><b>업체 AS 안내</b><Markdown text={result.guide} /></div>}
          <div className="row"><span className="spacer" />
            <button className="btn ghost" onClick={onClose}>닫기</button>
            <button className="btn primary" onClick={() => setRound((n) => n + 1)}>다시 시도</button></div>
        </div>
      )}

      {form && !result && (
        <div className="stack as-form">
          <p className="muted small" style={{ margin: 0 }}>입력한 내용은 <b>{form.company.name}</b>에 바로 전달하고 AI VOC에는 남기지 않습니다. 제품·증상은 상담 내용에서 미리 채웠어요. 틀린 부분은 고쳐 주세요.</p>
          {hasMember && <label className="row small" style={{ gap: 6 }}><input type="checkbox" checked={useMember} onChange={(e) => fillMember(e.target.checked)} />회원 정보(이름·연락처) 불러오기</label>}
          {form.fields.map((f) => (
            <label className="fld" key={f.key}>
              <span className={`lbl ${f.required ? 'req' : ''}`}>{f.label}{f.personal && <span className="muted small"> · 개인정보</span>}</span>
              {f.type === 'textarea' ? <textarea className="textarea short" value={values[f.key] ?? ''} maxLength={1000} onChange={(e) => set(f.key, e.target.value)} />
                : f.type === 'file' ? <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => setPhoto(e.target.files?.[0] ?? null)} />
                  : <input className="input" type={f.type} value={values[f.key] ?? ''} maxLength={200} autoComplete={f.key === 'phone' ? 'tel' : f.key === 'name' ? 'name' : f.key === 'address' ? 'street-address' : 'off'}
                    onChange={(e) => set(f.key, e.target.value)} />}
            </label>
          ))}
          <div className="consent">
            <b>개인정보 제3자 제공 동의 (필수)</b>
            <dl>
              <dt>받는 곳</dt><dd>{form.consent.recipient}</dd>
              <dt>항목</dt><dd>{form.consent.items.join(', ')}</dd>
              <dt>목적</dt><dd>{form.consent.purpose}</dd>
              <dt>보유 기간</dt><dd>{form.consent.retention}</dd>
            </dl>
            <label className="row" style={{ gap: 6 }}><input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} />위 내용에 동의합니다.</label>
          </div>
          {err && <div className="hint err" role="alert">{err}</div>}
          <div className="row"><span className="spacer" />
            <button className="btn ghost" onClick={onClose} disabled={busy}>취소</button>
            <button className="btn primary" onClick={submit} disabled={busy}>{busy ? '접수 중…' : '접수하기'}</button></div>
        </div>
      )}
    </Modal>
  )
}
