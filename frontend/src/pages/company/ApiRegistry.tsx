import { useState, type DragEvent } from 'react'
import { getUser } from '../../api/client'
import { Badge, Icon, useToast } from '../../components/ui'

type Method = 'GET' | 'POST' | 'PUT' | 'DELETE'
type Auth = 'none' | 'api_key' | 'bearer'
interface Api { id: number; name: string; method: Method; url: string; auth: Auth; spec: string; created_at: string }

const AUTH_LABEL: Record<Auth, string> = { none: '인증 없음', api_key: 'API Key', bearer: 'Bearer 토큰' }
const METHODS: Method[] = ['GET', 'POST', 'PUT', 'DELETE']

// 화면 시안: 백엔드 저장·AI 호출은 아직 없다. 이 브라우저(localStorage)에만 업체별로 저장한다.
const key = () => `voc.apis.${getUser()?.company_id ?? 0}`
const loadApis = (): Api[] => { try { return JSON.parse(localStorage.getItem(key()) || '[]') } catch { return [] } }
const EMPTY = { name: '', method: 'GET' as Method, url: '', auth: 'none' as Auth, spec: '' }

export default function ApiRegistry() {
  const [apis, setApis] = useState<Api[]>(loadApis)
  const [form, setForm] = useState(EMPTY)
  const [specTab, setSpecTab] = useState<'write' | 'upload'>('write')
  const [drag, setDrag] = useState(false)
  const toast = useToast()
  const set = <K extends keyof typeof EMPTY>(k: K, v: (typeof EMPTY)[K]) => setForm((f) => ({ ...f, [k]: v }))

  const persist = (rows: Api[]) => { setApis(rows); localStorage.setItem(key(), JSON.stringify(rows)) }
  const urlOk = /^https?:\/\/\S+$/.test(form.url.trim())
  const save = () => {
    if (!form.name.trim()) { toast('API 이름을 입력하세요.', true); return }
    if (!urlOk) { toast('API 주소를 http:// 또는 https:// 로 시작하게 입력하세요.', true); return }
    persist([{ ...form, id: Date.now(), name: form.name.trim(), url: form.url.trim(), spec: form.spec.trim(), created_at: new Date().toISOString().slice(0, 10) }, ...apis])
    setForm(EMPTY); toast('API를 등록했습니다. (화면 시안 — 이 브라우저에만 저장)')
  }
  const readFile = async (file: File | undefined) => {
    if (!file) return
    set('spec', await file.text()); setSpecTab('write')
    if (!form.name) set('name', file.name.replace(/\.[^.]+$/, ''))
    toast(`'${file.name}' 명세를 불러왔습니다.`)
  }
  const onDrop = (e: DragEvent) => { e.preventDefault(); setDrag(false); readFile(e.dataTransfer.files?.[0]) }

  return (
    <>
      <div className="page-title"><span className="title-ico"><Icon name="plug" size={22} /></span>
        <div>API 등록<div className="page-desc">AI 상담원이 주문 조회·재고 확인 같은 업체 시스템을 호출할 수 있도록 API를 등록합니다.</div></div></div>
      <div className="notice info"><Icon name="info" size={16} />화면 시안입니다. 등록한 API는 이 브라우저에만 저장되고, AI 상담원이 아직 실제로 호출하지는 않습니다.</div>

      <div className="grid g-main-side">
        <section className="card">
          <div className="card-title"><Icon name="plus" size={18} />새로운 API 등록</div>
          <div className="field-grid">
            <label className="fld span-2"><span className="lbl req">API 이름</span>
              <input className="input" placeholder="예: 주문 배송 조회" value={form.name} onChange={(e) => set('name', e.target.value)} /></label>
            <div className="fld span-2"><span className="lbl req">API 주소</span>
              <div className="input-group">
                <select className="select" aria-label="HTTP 메서드" value={form.method} onChange={(e) => set('method', e.target.value as Method)}>
                  {METHODS.map((m) => <option key={m}>{m}</option>)}
                </select>
                <input className="input" placeholder="https://api.example.com/v1/orders/{order_id}" value={form.url} onChange={(e) => set('url', e.target.value)}
                  aria-invalid={!!form.url && !urlOk} />
              </div>
              {form.url && !urlOk && <span className="hint err">http:// 또는 https:// 로 시작해야 합니다.</span>}</div>
            <label className="fld"><span className="lbl">인증 방식</span>
              <select className="select" value={form.auth} onChange={(e) => set('auth', e.target.value as Auth)}>
                {Object.entries(AUTH_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select></label>
            {form.auth !== 'none' && <label className="fld"><span className="lbl">인증 값</span>
              <input className="input" disabled placeholder="본 개발에서 서버에 안전하게 저장" /></label>}
            <div className="fld span-2"><span className="lbl">API 명세</span>
              <div className="seg-tabs" role="tablist">
                <button role="tab" aria-selected={specTab === 'write'} className={specTab === 'write' ? 'on' : ''} onClick={() => setSpecTab('write')}><Icon name="code" size={14} />직접 작성</button>
                <button role="tab" aria-selected={specTab === 'upload'} className={specTab === 'upload' ? 'on' : ''} onClick={() => setSpecTab('upload')}><Icon name="upload" size={14} />파일 업로드</button>
              </div>
              {specTab === 'write'
                ? <textarea className="textarea mono" value={form.spec} onChange={(e) => set('spec', e.target.value)}
                    placeholder={'OpenAPI(JSON·YAML) 또는 설명\n예: order_id 를 받아 배송 상태(status)와 송장번호(tracking_no)를 돌려준다.'} />
                : (
                  <label className={`dropzone ${drag ? 'drag' : ''}`} onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)} onDrop={onDrop}>
                    <Icon name="upload" size={26} />
                    <b>명세 파일을 끌어다 놓거나 클릭해서 선택</b>
                    <span className="small muted">.json .yaml .yml .txt .md</span>
                    <input type="file" hidden accept=".json,.yaml,.yml,.txt,.md" onChange={(e) => readFile(e.target.files?.[0])} />
                  </label>
                )}</div>
          </div>
          <div className="row mt-16"><span className="spacer" />
            <button className="btn ghost" onClick={() => setForm(EMPTY)}>취소</button>
            <button className="btn primary" onClick={save}><Icon name="check" size={15} />등록</button></div>
        </section>

        <aside className="card tint">
          <div className="card-title"><Icon name="info" size={18} />작성 도움말</div>
          <ul className="help-list">
            <li>AI 상담원은 <b>API 이름과 명세</b>를 보고 언제 이 API를 부를지 판단합니다. 무엇을 받아 무엇을 돌려주는지 구체적으로 적어 주세요.</li>
            <li>주소의 <code>{'{order_id}'}</code> 같은 자리는 상담 중 고객에게 받은 값으로 채웁니다.</li>
            <li>인증 값(키·토큰)은 화면에 다시 보이지 않게 서버에 저장할 예정입니다.</li>
          </ul>
        </aside>
      </div>

      <div className="section-head"><b>등록된 API</b><span className="count">{apis.length}</span></div>
      <div className="api-cards">
        {apis.map((a) => (
          <div className="api-card" key={a.id}>
            <div className="row"><span className={`method m-${a.method}`}>{a.method}</span><b className="ellipsis grow">{a.name}</b>
              <button className="icon-btn xs danger" aria-label={`${a.name} 삭제`} title="삭제" onClick={() => confirm(`'${a.name}' API를 지울까요?`) && persist(apis.filter((x) => x.id !== a.id))}><Icon name="trash" size={14} /></button></div>
            <code className="api-url ellipsis">{a.url}</code>
            <div className="small spec">{a.spec || '(명세 없음)'}</div>
            <div className="row small muted"><Icon name="key" size={13} />{AUTH_LABEL[a.auth ?? 'none']}<span className="spacer" /><Badge tone="warn">미연결</Badge>{a.created_at}</div>
          </div>
        ))}
        {!apis.length && (
          <div className="api-card empty-card"><Icon name="plug" size={24} /><b>등록된 API가 없습니다</b><span className="small muted">위에서 첫 API를 등록해 보세요.</span></div>
        )}
      </div>
    </>
  )
}
