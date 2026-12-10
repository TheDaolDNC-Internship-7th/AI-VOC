import { useState } from 'react'
import { getUser } from '../../api/client'
import { Icon, useToast } from '../../components/ui'

type Method = 'GET' | 'POST' | 'PUT' | 'DELETE'
interface Api { id: number; name: string; method: Method; url: string; spec: string; created_at: string }

const METHODS: Method[] = ['GET', 'POST', 'PUT', 'DELETE']

// 화면 시안: 백엔드 저장·AI 호출은 아직 없다. 이 브라우저(localStorage)에만 업체별로 저장한다.
const key = () => `voc.apis.${getUser()?.company_id ?? 0}`
const loadApis = (): Api[] => { try { return JSON.parse(localStorage.getItem(key()) || '[]') } catch { return [] } }
const EMPTY = { name: '', method: 'GET' as Method, url: '', spec: '' }

export default function ApiRegistry() {
  const [apis, setApis] = useState<Api[]>(loadApis)
  const [form, setForm] = useState(EMPTY)
  const [specTab, setSpecTab] = useState<'write' | 'upload'>('write')
  const toast = useToast()
  const set = <K extends keyof typeof EMPTY>(k: K, v: (typeof EMPTY)[K]) => setForm((f) => ({ ...f, [k]: v }))

  const persist = (rows: Api[]) => { setApis(rows); localStorage.setItem(key(), JSON.stringify(rows)) }
  const urlOk = /^https?:\/\/\S+$/.test(form.url.trim())
  const save = () => {
    if (!form.name.trim()) { toast('API 이름을 입력하세요.', true); return }
    if (!urlOk) { toast('API 주소를 http:// 또는 https:// 로 시작하게 입력하세요.', true); return }
    persist([{ ...form, id: Date.now(), name: form.name.trim(), url: form.url.trim(), spec: form.spec.trim(), created_at: new Date().toISOString().slice(0, 10) }, ...apis])
    setForm(EMPTY); toast('API를 등록했습니다.')
  }
  const readFile = async (file: File | undefined) => {
    if (!file) return
    set('spec', await file.text()); setSpecTab('write')
    if (!form.name) set('name', file.name.replace(/\.[^.]+$/, ''))
  }

  return (
    <>
      <div className="page-title">API 등록</div>
      <div className="page-desc">AI 상담원이 주문 조회 같은 업체 시스템을 호출할 수 있도록 API를 등록합니다.</div>
      <div className="notice info">화면 시안입니다. 등록한 API는 이 브라우저에만 저장되고, AI 상담원이 아직 호출하지는 않습니다.</div>

      <section className="card">
        <div className="card-title">새로운 API 등록</div>
        <div className="field-grid one">
          <label className="fld"><span className="lbl req">API 이름</span>
            <input className="input" placeholder="예: 주문 배송 조회" value={form.name} onChange={(e) => set('name', e.target.value)} /></label>
          <div className="fld"><span className="lbl req">API 주소</span>
            <div className="input-group">
              <select className="select" aria-label="HTTP 메서드" value={form.method} onChange={(e) => set('method', e.target.value as Method)}>
                {METHODS.map((m) => <option key={m}>{m}</option>)}
              </select>
              <input className="input" placeholder="https://api.example.com/v1/orders/{order_id}" value={form.url} onChange={(e) => set('url', e.target.value)}
                aria-invalid={!!form.url && !urlOk} />
            </div>
            {form.url && !urlOk && <span className="hint err">http:// 또는 https:// 로 시작해야 합니다.</span>}</div>
          <div className="fld"><span className="lbl">API 명세</span>
            <div className="seg-tabs" role="tablist">
              <button role="tab" aria-selected={specTab === 'write'} className={specTab === 'write' ? 'on' : ''} onClick={() => setSpecTab('write')}>직접 작성</button>
              <button role="tab" aria-selected={specTab === 'upload'} className={specTab === 'upload' ? 'on' : ''} onClick={() => setSpecTab('upload')}>파일 업로드</button>
            </div>
            {specTab === 'write'
              ? <textarea className="textarea mono" value={form.spec} onChange={(e) => set('spec', e.target.value)}
                  placeholder={'OpenAPI(JSON·YAML) 또는 설명\n예: order_id 를 받아 배송 상태와 송장번호를 돌려준다.'} />
              : (
                <label className="dropzone">
                  <span>명세 파일 선택 (.json .yaml .yml .txt .md)</span>
                  <input type="file" hidden accept=".json,.yaml,.yml,.txt,.md" onChange={(e) => readFile(e.target.files?.[0])} />
                </label>
              )}</div>
        </div>
        <div className="row mt-16"><span className="spacer" />
          <button className="btn ghost" onClick={() => setForm(EMPTY)}>취소</button>
          <button className="btn primary" onClick={save}>등록</button></div>
      </section>

      <div className="section-head"><b>등록된 API</b><span className="muted small">{apis.length}개</span></div>
      <div className="api-cards">
        {apis.map((a) => (
          <div className="api-card" key={a.id}>
            <div className="row"><span className="method">{a.method}</span><b className="ellipsis grow">{a.name}</b>
              <button className="icon-btn xs danger" aria-label={`${a.name} 삭제`} title="삭제" onClick={() => confirm(`'${a.name}' API를 지울까요?`) && persist(apis.filter((x) => x.id !== a.id))}><Icon name="trash" size={14} /></button></div>
            <code className="api-url ellipsis">{a.url}</code>
            <div className="small spec">{a.spec || '(명세 없음)'}</div>
          </div>
        ))}
        {!apis.length && <div className="empty">등록된 API가 없습니다.</div>}
      </div>
    </>
  )
}
