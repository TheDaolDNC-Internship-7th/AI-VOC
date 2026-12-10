import { useState } from 'react'
import { getUser } from '../../api/client'
import { useToast } from '../../components/ui'

interface Api { id: number; url: string; spec: string; created_at: string }

// 화면 시안: 백엔드 저장·AI 호출은 아직 없다. 이 브라우저(localStorage)에만 업체별로 저장한다.
const key = () => `voc.apis.${getUser()?.company_id ?? 0}`
const loadApis = (): Api[] => { try { return JSON.parse(localStorage.getItem(key()) || '[]') } catch { return [] } }

export default function ApiRegistry() {
  const [apis, setApis] = useState<Api[]>(loadApis)
  const [url, setUrl] = useState('')
  const [spec, setSpec] = useState('')
  const [editing, setEditing] = useState(false)
  const toast = useToast()

  const persist = (rows: Api[]) => { setApis(rows); localStorage.setItem(key(), JSON.stringify(rows)) }
  const reset = () => { setUrl(''); setSpec(''); setEditing(false) }
  const save = () => {
    if (!/^https?:\/\/\S+$/.test(url.trim())) { toast('API 주소를 http:// 또는 https:// 로 시작하게 입력하세요.', true); return }
    persist([{ id: Date.now(), url: url.trim(), spec: spec.trim(), created_at: new Date().toISOString().slice(0, 10) }, ...apis])
    reset(); toast('등록했습니다. (화면 시안 — 이 브라우저에만 저장)')
  }
  const upload = async (file: File | undefined) => {
    if (!file) return
    setSpec(await file.text()); setEditing(true)
  }
  const title = (a: Api) => { try { return new URL(a.url).host } catch { return a.url } }

  return (
    <div className="setup">
      <div className="notice">화면 시안입니다. 등록한 API는 이 브라우저에만 저장되고, AI 상담원이 실제로 호출하지는 않습니다.</div>
      <div className="row">
        <h3 className="setup-h" style={{ margin: 0 }}>새로운 API 등록</h3>
        <span className="spacer" />
        <button className="btn-pill primary" onClick={save}>저장</button>
        <button className="btn-pill" onClick={reset}>취소</button>
      </div>
      <label className="field-label" htmlFor="api-url">API 주소</label>
      <input id="api-url" className="field" placeholder="https://api.example.com/v1/orders" value={url} onChange={(e) => setUrl(e.target.value)} />
      <label className="field-label" htmlFor="api-spec">API 명세</label>
      {editing || spec
        ? <textarea id="api-spec" className="field area tall" autoFocus value={spec} onChange={(e) => setSpec(e.target.value)}
            placeholder="OpenAPI(JSON·YAML) 또는 설명: 어떤 요청에 무엇을 돌려주는지" />
        : (
          <div className="drop-zone">
            <button className="link-btn" onClick={() => setEditing(true)}>작성</button>
            <span className="muted">또는</span>
            <label className="link-btn">업로드<input type="file" hidden accept=".json,.yaml,.yml,.txt,.md" onChange={(e) => upload(e.target.files?.[0])} /></label>
          </div>
        )}

      <h3 className="setup-h">등록된 API</h3>
      <div className="api-cards">
        {apis.map((a) => (
          <div className="api-card" key={a.id}>
            <div className="row"><b className="ellipsis">{title(a)}</b><span className="spacer" />
              <button className="link-btn danger" onClick={() => confirm('이 API를 지울까요?') && persist(apis.filter((x) => x.id !== a.id))}>삭제</button></div>
            <div className="small muted ellipsis">{a.url}</div>
            <div className="small spec">{a.spec || '(명세 없음)'}</div>
            <div className="small muted">{a.created_at} 등록</div>
          </div>
        ))}
        {!apis.length && <div className="api-card empty-card">등록된 API가 없습니다.</div>}
      </div>
    </div>
  )
}
