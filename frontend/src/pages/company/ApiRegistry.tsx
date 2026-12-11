import { useEffect, useState } from 'react'
import { api, getUser } from '../../api/client'
import { Badge, Icon, Modal, Switch, useToast } from '../../components/ui'

// 업체 시스템 API 등록 (서버 저장). 용도 'AS 접수'로 켜 둔 API 하나가 채팅 AS 접수 대행(경로 A)에 쓰인다.
// 인증 키·회신 서명 키는 서버가 암호화해 저장하고, 화면에는 가린 값만 보인다.
type Purpose = 'as_intake' | 'other'
type AuthType = 'none' | 'bearer' | 'header'
interface FieldMap { key: string; field: string; required: boolean }
interface Api {
  id: number; name: string; purpose: Purpose; method: string; url: string; spec: string; auth_type: AuthType; auth_header: string
  has_secret: boolean; secret_masked: string; field_map: FieldMap[]; receipt_path: string; enabled: boolean; webhook_url: string; updated_at: string
}
interface StdField { key: string; label: string; personal: boolean }
interface Meta { fields: StdField[]; methods: string[]; dev: boolean }
interface Webhook { url: string; secret: string; sample: Record<string, unknown>; headers: Record<string, string>; statuses: Record<string, string> }
type TestResult = { ok: true; status: number; receipt_no: string; request: unknown; response: string; ms: number } | { ok: false; error: string; ms: number }

interface FormState {
  name: string; purpose: Purpose; method: string; url: string; spec: string; auth_type: AuthType; auth_header: string
  auth_secret: string; fields: Record<string, { use: boolean; field: string; required: boolean }>; receipt_path: string; enabled: boolean
}
const DEFAULT_FIELDS: Record<string, [string, boolean]> = {   // 표준 항목 → 업체 필드 이름 예시, 필수
  name: ['customer_name', true], phone: ['customer_phone', true], address: ['address', false], product: ['model', false],
  purchase_date: ['purchase_date', false], symptom: ['symptom', true], photo: ['photo', false],
}
const empty = (): FormState => ({
  name: '', purpose: 'as_intake', method: 'POST', url: '', spec: '', auth_type: 'none', auth_header: 'X-API-Key', auth_secret: '',
  fields: Object.fromEntries(Object.entries(DEFAULT_FIELDS).map(([k, [f, r]]) => [k, { use: ['name', 'phone', 'symptom'].includes(k), field: f, required: r }])),
  receipt_path: 'receipt_no', enabled: true,
})
const fromApi = (a: Api): FormState => {
  const f = empty()
  for (const k of Object.keys(f.fields)) f.fields[k].use = false
  for (const m of a.field_map) f.fields[m.key] = { use: true, field: m.field, required: m.required }
  return { ...f, name: a.name, purpose: a.purpose, method: a.method, url: a.url, spec: a.spec, auth_type: a.auth_type,
    auth_header: a.auth_header || 'X-API-Key', receipt_path: a.receipt_path, enabled: a.enabled }
}
const AUTH_LABEL: Record<AuthType, string> = { none: '없음', bearer: 'Bearer 토큰', header: '헤더 키' }
const LEGACY_KEY = () => `voc.apis.${getUser()?.company_id ?? 0}`   // 예전 시안(브라우저 저장) 데이터

export default function ApiRegistry() {
  const [apis, setApis] = useState<Api[]>([])
  const [meta, setMeta] = useState<Meta | null>(null)
  const [form, setForm] = useState<FormState>(empty)
  const [editId, setEditId] = useState<number | null>(null)
  const [saving, setSaving] = useState(false)
  const [test, setTest] = useState<{ api: Api; result: TestResult | null } | null>(null)
  const [hook, setHook] = useState<Api | null>(null)
  const [legacy, setLegacy] = useState<{ name: string }[]>(() => { try { return JSON.parse(localStorage.getItem(LEGACY_KEY()) || '[]') } catch { return [] } })
  const toast = useToast()

  const load = () => api.get<Api[]>('/api/company/apis').then(setApis).catch((e) => toast((e as Error).message, true))
  useEffect(() => { load(); api.get<Meta>('/api/company/apis/meta').then(setMeta) }, [])

  const set = <K extends keyof FormState>(k: K, v: FormState[K]) => setForm((f) => ({ ...f, [k]: v }))
  const setField = (key: string, patch: Partial<FormState['fields'][string]>) =>
    setForm((f) => ({ ...f, fields: { ...f.fields, [key]: { ...f.fields[key], ...patch } } }))
  const editing = apis.find((a) => a.id === editId)
  const reset = () => { setForm(empty()); setEditId(null) }
  const demoUrl = `http://127.0.0.1:8000/api/dev/fake-vendor/as/${getUser()?.company_id ?? 0}`
  const fillDemo = () => setForm({ ...empty(), name: 'AS 접수 (데모 업체 API)', url: demoUrl, auth_type: 'bearer', auth_secret: 'demo-token',
    receipt_path: 'data.receipt_no', spec: '데모 업체 API (개발 환경 전용). 접수번호를 돌려주고 잠시 뒤 처리 결과를 회신한다.' })

  const save = async () => {
    if (!form.name.trim()) { toast('API 이름을 입력하세요.', true); return }
    if (!/^https?:\/\/\S+$/.test(form.url.trim())) { toast('API 주소를 https:// 로 시작하게 입력하세요.', true); return }
    const body = {
      name: form.name, purpose: form.purpose, method: form.method, url: form.url, spec: form.spec, auth_type: form.auth_type,
      auth_header: form.auth_header, enabled: form.enabled, receipt_path: form.purpose === 'as_intake' ? form.receipt_path : '',
      // 비워 두면 저장된 키를 그대로 둔다 (새로 등록할 때는 키 없음)
      auth_secret: form.auth_secret ? form.auth_secret : editId ? null : '',
      field_map: form.purpose === 'as_intake'
        ? Object.entries(form.fields).filter(([, v]) => v.use).map(([key, v]) => ({ key, field: v.field, required: v.required })) : [],
    }
    setSaving(true)
    try {
      if (editId) await api.put(`/api/company/apis/${editId}`, body)
      else await api.post('/api/company/apis', body)
      toast(editId ? 'API를 수정했습니다.' : 'API를 등록했습니다.'); reset(); load()
    } catch (e) { toast((e as Error).message, true) } finally { setSaving(false) }
  }
  const remove = async (a: Api) => {
    if (!confirm(`'${a.name}' API를 지울까요?${a.purpose === 'as_intake' ? ' 채팅 AS 접수 대행이 멈추고 안내 문구로만 안내합니다.' : ''}`)) return
    try { await api.del(`/api/company/apis/${a.id}`); toast('지웠습니다.'); if (editId === a.id) reset(); load() } catch (e) { toast((e as Error).message, true) }
  }
  const runTest = async (a: Api) => {
    setTest({ api: a, result: null })
    try { setTest({ api: a, result: await api.post<TestResult>(`/api/company/apis/${a.id}/test`) }) }
    catch (e) { setTest({ api: a, result: { ok: false, error: (e as Error).message, ms: 0 } }) }
  }
  const dropLegacy = () => { localStorage.removeItem(LEGACY_KEY()); setLegacy([]) }
  const readFile = async (file: File | undefined) => { if (file) set('spec', await file.text()) }

  return (
    <>
      <div className="page-title">API 등록</div>
      <div className="page-desc">업체 시스템 API를 등록합니다. 용도를 'AS 접수'로 켜 두면 고객이 채팅에서 바로 AS를 접수할 수 있습니다 ('업체 설정'의 '외부 API 사용'도 켜야 합니다).</div>
      {legacy.length > 0 && (
        <div className="notice info"><Icon name="info" size={16} />
          <span className="grow">이 브라우저에 예전 화면 시안으로 저장한 API {legacy.length}개가 있습니다 ({legacy.map((l) => l.name).join(', ')}). 서버로 자동으로 옮기지 않으니 필요하면 아래에서 다시 등록하세요.</span>
          <button className="btn sm" onClick={dropLegacy}>시안 데이터 지우기</button></div>
      )}

      <section className="card">
        <div className="card-title">{editing ? `API 수정 · ${editing.name}` : '새로운 API 등록'}
          <span className="spacer" />{meta?.dev && !editId && <button className="btn sm" onClick={fillDemo}>데모 업체 API 값 채우기</button>}</div>
        <div className="field-grid">
          <label className="fld"><span className="lbl req">API 이름</span>
            <input className="input" placeholder="예: AS 접수" value={form.name} maxLength={50} onChange={(e) => set('name', e.target.value)} /></label>
          <div className="fld"><span className="lbl">용도</span>
            <div className="row">
              <div className="seg-tabs" role="tablist">
                <button role="tab" aria-selected={form.purpose === 'as_intake'} className={form.purpose === 'as_intake' ? 'on' : ''} onClick={() => set('purpose', 'as_intake')}>AS 접수</button>
                <button role="tab" aria-selected={form.purpose === 'other'} className={form.purpose === 'other' ? 'on' : ''} onClick={() => set('purpose', 'other')}>기타 (준비 중)</button>
              </div>
              <span className="spacer" /><span className="small muted">사용</span><Switch checked={form.enabled} label="사용" onChange={(v) => set('enabled', v)} />
            </div>
            {form.purpose === 'as_intake' && <span className="hint">AS 접수 API는 업체마다 하나만 켤 수 있습니다. 새로 켜면 다른 AS 접수 API는 꺼집니다.</span>}</div>
          <div className="fld span-2"><span className="lbl req">API 주소</span>
            <div className="input-group">
              <select className="select" aria-label="HTTP 메서드" value={form.method} onChange={(e) => set('method', e.target.value)}>
                {(meta?.methods ?? ['POST']).map((m) => <option key={m}>{m}</option>)}
              </select>
              <input className="input" placeholder="https://api.example.com/v1/as-requests" value={form.url} onChange={(e) => set('url', e.target.value)} />
            </div>
            <span className="hint">https 주소만 등록할 수 있고 내부망 주소는 막습니다.{meta?.dev && ' 개발 환경에서는 http와 127.0.0.1(데모 업체 API)도 됩니다.'}</span></div>
          <div className="fld"><span className="lbl">인증 방식</span>
            <select className="select" value={form.auth_type} onChange={(e) => set('auth_type', e.target.value as AuthType)}>
              {(Object.keys(AUTH_LABEL) as AuthType[]).map((k) => <option key={k} value={k}>{AUTH_LABEL[k]}</option>)}
            </select></div>
          {form.auth_type !== 'none' && (
            <div className="fld"><span className="lbl">{form.auth_type === 'header' ? '헤더 이름 · 키' : '토큰'}</span>
              <div className="row">
                {form.auth_type === 'header' && <input className="input" style={{ width: 150 }} aria-label="헤더 이름" value={form.auth_header} onChange={(e) => set('auth_header', e.target.value)} />}
                <input className="input grow" type="password" autoComplete="new-password" aria-label="인증 키" value={form.auth_secret} onChange={(e) => set('auth_secret', e.target.value)}
                  placeholder={editing?.has_secret ? `저장됨 ${editing.secret_masked} (바꿀 때만 입력)` : '키 입력'} />
              </div>
              <span className="hint">암호화해서 저장하고 다시 보여 주지 않습니다.</span></div>
          )}
        </div>

        {form.purpose === 'as_intake' && (
          <div className="mt-16">
            <div className="lbl">접수 항목 <span className="muted small">— 고객 팝업에서 받을 항목과 업체 API의 필드 이름 (a.b 처럼 쓰면 묶음 안에 넣음)</span></div>
            <table className="tbl map-tbl">
              <thead><tr><th>보내기</th><th>표준 항목</th><th>업체 필드 이름</th><th>필수</th></tr></thead>
              <tbody>{(meta?.fields ?? []).map((sf) => {
                const v = form.fields[sf.key]
                return (
                  <tr key={sf.key} className={v.use ? '' : 'off'}>
                    <td><input type="checkbox" aria-label={`${sf.label} 보내기`} checked={v.use} onChange={(e) => setField(sf.key, { use: e.target.checked })} /></td>
                    <td className="l">{sf.label}{sf.personal && <> <Badge tone="warn">개인정보</Badge></>}</td>
                    <td><input className="input" aria-label={`${sf.label} 업체 필드 이름`} disabled={!v.use} value={v.field} onChange={(e) => setField(sf.key, { field: e.target.value })} /></td>
                    <td><input type="checkbox" aria-label={`${sf.label} 필수`} disabled={!v.use} checked={v.required} onChange={(e) => setField(sf.key, { required: e.target.checked })} /></td>
                  </tr>
                )
              })}</tbody>
            </table>
            <label className="fld mt-16" style={{ maxWidth: 360 }}><span className="lbl">응답의 접수번호 위치</span>
              <input className="input mono" placeholder="data.receipt_no" value={form.receipt_path} onChange={(e) => set('receipt_path', e.target.value)} />
              <span className="hint">업체 응답 JSON에서 접수번호가 있는 곳. 예: {'{"data": {"receipt_no": "A-1"}}'} → data.receipt_no</span></label>
          </div>
        )}

        <label className="fld mt-16"><span className="lbl">API 명세·메모</span>
          <textarea className="textarea mono short" value={form.spec} onChange={(e) => set('spec', e.target.value)} placeholder="업체 담당자, 명세 위치, 특이 사항 등" />
          <span className="row small"><label className="link-btn">명세 파일에서 불러오기<input type="file" hidden accept=".json,.yaml,.yml,.txt,.md" onChange={(e) => readFile(e.target.files?.[0])} /></label></span></label>
        <div className="row mt-16"><span className="spacer" />
          <button className="btn ghost" onClick={reset}>{editId ? '수정 취소' : '비우기'}</button>
          <button className="btn primary" onClick={save} disabled={saving}>{saving ? '저장 중…' : editId ? '저장' : '등록'}</button></div>
      </section>

      <div className="section-head"><b>등록된 API</b><span className="muted small">{apis.length}개</span></div>
      <div className="api-cards">
        {apis.map((a) => (
          <div className={`api-card ${a.enabled ? '' : 'off'}`} key={a.id}>
            <div className="row"><span className="method">{a.method}</span><b className="ellipsis grow">{a.name}</b>
              <Badge tone={a.purpose === 'as_intake' ? 'blue' : undefined}>{a.purpose === 'as_intake' ? 'AS 접수' : '기타'}</Badge>
              {!a.enabled && <Badge tone="outline">꺼짐</Badge>}</div>
            <code className="api-url ellipsis">{a.url}</code>
            <div className="small muted">인증 {AUTH_LABEL[a.auth_type]}{a.has_secret ? ` (${a.secret_masked})` : ''}{a.purpose === 'as_intake' && ` · 항목 ${a.field_map.length}개 · 접수번호 ${a.receipt_path}`}</div>
            <div className="row api-actions">
              <button className="btn sm" onClick={() => runTest(a)}><Icon name="plug" size={13} />시험 호출</button>
              {a.purpose === 'as_intake' && <button className="btn sm" onClick={() => setHook(a)}><Icon name="key" size={13} />회신 설정</button>}
              <span className="spacer" />
              <button className="icon-btn xs" title="수정" aria-label={`${a.name} 수정`} onClick={() => { setEditId(a.id); setForm(fromApi(a)); scrollTo({ top: 0, behavior: 'smooth' }) }}><Icon name="edit" size={14} /></button>
              <button className="icon-btn xs danger" title="삭제" aria-label={`${a.name} 삭제`} onClick={() => remove(a)}><Icon name="trash" size={14} /></button>
            </div>
          </div>
        ))}
        {!apis.length && <div className="empty">등록된 API가 없습니다.</div>}
      </div>

      {test && (
        <Modal title={`시험 호출 · ${test.api.name}`} onClose={() => setTest(null)} width={640}>
          {!test.result && <div className="state-card"><span className="spinner" />[테스트] 표시를 붙인 가짜 값으로 호출하는 중…</div>}
          {test.result && !test.result.ok && <div className="notice"><Icon name="info" size={16} />{test.result.error}</div>}
          {test.result?.ok && (
            <div className="stack">
              <div className="notice info"><Icon name="check" size={16} />HTTP {test.result.status} · 접수번호 <b className="mono">{test.result.receipt_no}</b> · {(test.result.ms / 1000).toFixed(1)}초</div>
              <div><div className="lbl">보낸 본문 (가짜 값)</div><pre className="code-box">{JSON.stringify(test.result.request, null, 1)}</pre></div>
              <div><div className="lbl">받은 응답</div><pre className="code-box">{test.result.response}</pre></div>
            </div>
          )}
          <p className="muted small">시험 호출은 접수 기록을 만들지 않고, 요청에 X-VOC-Test: 1 헤더를 붙입니다.</p>
        </Modal>
      )}
      {hook && <WebhookModal a={hook} onClose={() => setHook(null)} />}
    </>
  )
}

/** 결과 회신 설정: 업체 시스템 담당자에게 전달할 회신 주소·서명 키·본문 예시. */
function WebhookModal({ a, onClose }: { a: Api; onClose: () => void }) {
  const [w, setW] = useState<Webhook | null>(null)
  const [show, setShow] = useState(false)
  const [check, setCheck] = useState<{ ok: boolean; signature?: string; timestamp?: string; body?: string; error?: string } | null>(null)
  const toast = useToast()
  useEffect(() => { api.get<Webhook>(`/api/company/apis/${a.id}/webhook`).then(setW).catch((e) => toast((e as Error).message, true)) }, [a.id, toast])
  const copy = (t: string) => navigator.clipboard?.writeText(t).then(() => toast('복사했습니다.'))
  const rotate = async () => {
    if (!confirm('서명 키를 새로 발급할까요? 업체 시스템에도 새 키를 넣어야 회신을 받을 수 있습니다.')) return
    setW(await api.post<Webhook>(`/api/company/apis/${a.id}/webhook/rotate`)); setShow(true); setCheck(null); toast('새 서명 키를 발급했습니다.')
  }
  return (
    <Modal title={`결과 회신 설정 · ${a.name}`} onClose={onClose} width={660}>
      {!w ? <div className="state-card"><span className="spinner" />불러오는 중…</div> : (
        <div className="stack">
          <p className="muted small" style={{ margin: 0 }}>업체 시스템이 AS 처리 상태가 바뀔 때마다 아래 주소로 알려 주면, 고객 사이드바 'AS 접수'에 표시됩니다. 같은 회신이 여러 번 와도 한 번만 반영합니다.</p>
          <div className="fld"><span className="lbl">회신 주소 (POST)</span>
            <div className="row"><code className="code-inline grow">{w.url}</code><button className="btn sm" onClick={() => copy(w.url)}>복사</button></div></div>
          <div className="fld"><span className="lbl">서명 키</span>
            <div className="row"><code className="code-inline grow">{show ? w.secret : '•'.repeat(20)}</code>
              <button className="btn sm" onClick={() => setShow((s) => !s)}>{show ? '가리기' : '보기'}</button>
              <button className="btn sm" onClick={() => copy(w.secret)}>복사</button>
              <button className="btn sm danger" onClick={rotate}>다시 발급</button></div></div>
          <div><div className="lbl">헤더</div><pre className="code-box">{Object.entries(w.headers).map(([k, v]) => `${k}: ${v}`).join('\n')}</pre></div>
          <div><div className="lbl">본문 예시 · status: {Object.entries(w.statuses).map(([k, v]) => `${k}(${v})`).join(', ')}</div>
            <pre className="code-box">{JSON.stringify(w.sample, null, 1)}</pre></div>
          <div className="row"><button className="btn" onClick={async () => setCheck(await api.post(`/api/company/apis/${a.id}/webhook/test`))}><Icon name="shield" size={14} />회신 시험</button>
            <span className="muted small">저장된 키로 예시 회신을 서명하고 검증해 봅니다 (접수 기록은 바뀌지 않음).</span></div>
          {check && (check.ok
            ? <div className="notice info"><Icon name="check" size={16} /><span>서명 검증 통과. 업체 개발자가 같은 값으로 계산해 비교할 수 있습니다.<br />
              <code className="small">X-VOC-Timestamp: {check.timestamp}<br />X-VOC-Signature: {check.signature}<br />본문: {check.body}</code></span></div>
            : <div className="notice"><Icon name="info" size={16} />{check.error ?? '서명 검증 실패'}</div>)}
        </div>
      )}
    </Modal>
  )
}
