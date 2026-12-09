import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import { Badge, Modal, PageHead, Tabs, useToast } from '../../components/ui'
import { ymd } from '../../lib/format'

interface Doc { id: number; title: string; kind: 'text' | 'pdf' | 'image'; filename: string | null; file_url: string | null; image_caption: string | null; tags: string | null; status: string; chunk_count: number; error: string | null; created_at: string }
interface Chunk { id: number; seq: number; text: string; meta: { type?: string; page?: number; section?: string; image?: string; caption?: string } }
interface Hit { doc_title: string; score: number; vector: number; keyword: number; text: string; meta: Chunk['meta'] }

const KIND: Record<string, [string, string]> = { text: ['텍스트', 'blue'], pdf: ['PDF', ''], image: ['이미지', 'warn'] }

export default function Knowledge() {
  const [docs, setDocs] = useState<Doc[]>([])
  const [viewing, setViewing] = useState<Doc | null>(null)
  const [editing, setEditing] = useState<Doc | null>(null)
  const toast = useToast()
  const prev = useRef<Map<number, string>>(new Map())
  const load = () => api.get<Doc[]>('/api/company/knowledge').then((rows) => {
    // 처리 중이던 문서가 끝나면 알림 (등록은 백그라운드에서 진행된다)
    for (const d of rows) {
      if (prev.current.get(d.id) !== 'processing') continue
      if (d.status === 'ready') toast(`'${d.title}' 등록을 마쳤습니다. (청크 ${d.chunk_count}개)`)
      else if (d.status === 'error') toast(`'${d.title}' 등록 실패: ${d.error ?? '오류'}`, true)
    }
    prev.current = new Map(rows.map((d) => [d.id, d.status]))
    setDocs(rows)
  })
  useEffect(() => { load() }, [])
  // 처리 중인 문서가 있는 동안 3초마다 다시 읽는다
  const processing = docs.some((d) => d.status === 'processing')
  useEffect(() => {
    if (!processing) return
    const t = setInterval(load, 3000)
    return () => clearInterval(t)
  }, [processing])

  const remove = async (d: Doc) => {
    if (!confirm(`'${d.title}' 을(를) 삭제할까요? 검색 데이터도 함께 지워집니다.`)) return
    await api.del(`/api/company/knowledge/${d.id}`); toast('삭제했습니다.'); load()
  }

  return (
    <>
      <PageHead crumb="업체 관리 › 지식(매뉴얼) 관리" title="지식(매뉴얼) 관리"
        desc="등록한 매뉴얼은 잘게 나눈 조각(청크)으로 저장되어 상담 챗봇의 근거(RAG)가 됩니다. 이미지는 그 자체로 검색되지 않으므로 '이미지 설명(메타데이터)'을 함께 저장합니다." />
      <div className="grid g-main-side">
        <div className="stack">
          <div className="card">
            <div className="table-meta">등록 지식 <b>&nbsp;{docs.length}</b>건<span className="spacer" /><span className="muted small">청크 합계 {docs.reduce((a, d) => a + d.chunk_count, 0)}개</span></div>
            <table className="tbl">
              <thead><tr><th>유형</th><th>제목</th><th>청크</th><th>등록일</th><th>상태</th><th>관리</th></tr></thead>
              <tbody>{docs.map((d) => (
                <tr key={d.id}>
                  <td><Badge tone={KIND[d.kind][1]}>{KIND[d.kind][0]}</Badge></td>
                  <td className="l">
                    <div className="row">
                      {d.kind === 'image' && d.file_url && <img src={d.file_url} alt="" style={{ width: 40, height: 40, objectFit: 'cover', borderRadius: 4, border: '1px solid var(--border)' }} />}
                      <div><b>{d.title}</b>{d.kind === 'image' && <div className="small muted ellipsis" style={{ maxWidth: 300 }}>설명: {d.image_caption || '(없음)'}</div>}
                        {d.filename && d.kind !== 'image' && <div className="small muted">{d.filename}</div>}</div>
                    </div>
                  </td>
                  <td className="num">{d.chunk_count}</td><td className="nowrap">{ymd(d.created_at)}</td>
                  <td>{d.status === 'ready' ? <Badge tone="ok">검색 가능</Badge>
                    : d.status === 'processing' ? <Badge tone="warn">처리 중…</Badge>
                    : <Badge tone="err">{d.error ?? '오류'}</Badge>}</td>
                  <td><div className="row" style={{ justifyContent: 'center' }}>
                    <button className="btn sm" disabled={d.status === 'processing'} onClick={() => setViewing(d)}>청크 보기</button>
                    {d.kind === 'image' && <button className="btn sm" onClick={() => setEditing(d)}>설명 수정</button>}
                    <button className="btn sm danger" onClick={() => remove(d)}>삭제</button>
                  </div></td>
                </tr>
              ))}</tbody>
            </table>
            {!docs.length && <div className="empty">등록한 지식이 없습니다. 오른쪽에서 매뉴얼을 등록하세요.</div>}
          </div>
          <SearchTest />
        </div>
        <Upload onDone={load} />
      </div>
      {viewing && <ChunksModal doc={viewing} onClose={() => setViewing(null)} />}
      {editing && <CaptionModal doc={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load() }} />}
    </>
  )
}

function Upload({ onDone }: { onDone: () => void }) {
  const [mode, setMode] = useState<'file' | 'text'>('file')
  const [title, setTitle] = useState('')
  const [text, setText] = useState('')
  const [caption, setCaption] = useState('')
  const [tags, setTags] = useState('')
  const [auto, setAuto] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const ref = useRef<HTMLInputElement>(null)
  const toast = useToast()
  const isImage = !!file && /\.(png|jpe?g|webp)$/i.test(file.name)

  const submit = async () => {
    const fd = new FormData()
    fd.append('title', title)
    if (mode === 'file') {
      if (!file) return toast('파일을 선택하세요.', true)
      fd.append('file', file)
      if (isImage) { fd.append('image_caption', caption); fd.append('tags', tags); fd.append('auto_caption', String(auto)) }
    } else {
      if (!text.trim()) return toast('내용을 입력하세요.', true)
      fd.append('text', text)
    }
    setBusy(true)
    try {
      await api.post<Doc>('/api/company/knowledge', fd)
      toast('등록을 시작했습니다. 처리가 끝나면 상태가 \'검색 가능\'으로 바뀝니다.')
      setTitle(''); setText(''); setCaption(''); setTags(''); setFile(null); if (ref.current) ref.current.value = ''
      onDone()
    } catch (e) { toast((e as Error).message, true) } finally { setBusy(false) }
  }

  return (
    <div className="card" style={{ alignSelf: 'start' }}>
      <div className="card-title">지식 등록</div>
      <Tabs items={[['file', '파일 업로드'], ['text', '직접 입력']]} value={mode} onChange={setMode} />
      <div className="stack" style={{ gap: 10 }}>
        <input className="input" placeholder="제목 (비우면 파일명)" value={title} onChange={(e) => setTitle(e.target.value)} />
        {mode === 'file' ? <>
          <input ref={ref} type="file" accept=".txt,.md,.pdf,.png,.jpg,.jpeg,.webp" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <div className="hint">지원: .txt .md .pdf(텍스트 PDF) .png .jpg .webp · 최대 20MB</div>
          {isImage && <>
            <textarea className="textarea" placeholder="이미지 설명 메타데이터 — 이 그림이 무엇을 보여주는지 (예: 세탁기 앞면 오른쪽 아래 배수 필터 위치)" value={caption} onChange={(e) => setCaption(e.target.value)} />
            <input className="input" placeholder="태그 (쉼표 구분, 예: 배수필터, OE)" value={tags} onChange={(e) => setTags(e.target.value)} />
            <label className="row small"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} />비전 모델로 설명 자동 생성 (입력한 설명에 덧붙임 · 설명이 비어 있으면 항상 생성)</label>
          </>}
        </> : (
          <>
            <textarea className="textarea" style={{ minHeight: 200 }} placeholder={'# 제목\n## 소제목\n내용…  (마크다운 제목 단위로 나눠 저장됩니다)'} value={text} onChange={(e) => setText(e.target.value)} />
          </>
        )}
        <button className="btn primary" disabled={busy} onClick={submit}>{busy ? '처리 중…' : '등록 (청크·임베딩)'}</button>
      </div>
      <div className="notice mt-16" style={{ marginBottom: 0 }}>
        <b>논의 포인트</b> — 스캔 PDF·표·그림이 많은 매뉴얼은 미니프로젝트의 OCR·그림 읽기 파이프라인을 붙일지, 이미지 설명을 업체가 직접 쓸지 비전 모델로 만들지 결정 필요
      </div>
    </div>
  )
}

function SearchTest() {
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<Hit[] | null>(null)
  const run = async () => { if (q.trim()) setHits(await api.post<Hit[]>('/api/company/knowledge/search-test', { query: q })) }
  return (
    <div className="card tint">
      <div className="card-title">검색 테스트 (RAG)<span className="right muted">고객 질문으로 어떤 근거가 찾아지는지 확인</span></div>
      <div className="row">
        <input className="input" style={{ flex: 1 }} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && run()} placeholder="예: 세탁기에 OE 가 떠요" />
        <button className="btn primary" onClick={run}>검색</button>
      </div>
      {hits && (hits.length ? hits.map((h, i) => (
        <div key={i} className="chunk mt-8" style={{ background: '#fff' }}>
          <div className="ch"><Badge tone="blue">#{i + 1} 점수 {h.score}</Badge><Badge tone="outline">의미 {h.vector}</Badge><Badge tone="outline">키워드 {h.keyword}</Badge><b>{h.doc_title}</b></div>
          <div className="row" style={{ alignItems: 'flex-start' }}>
            {h.meta.image && <img src={`/api/files/${h.meta.image}`} alt="" style={{ width: 64, borderRadius: 4 }} />}
            <span>{h.text}</span>
          </div>
        </div>
      )) : <div className="empty">기준 점수 이상인 결과가 없습니다 → 챗봇은 '답변 불가 안내 메시지'로 응답합니다.</div>)}
    </div>
  )
}

function ChunksModal({ doc, onClose }: { doc: Doc; onClose: () => void }) {
  const [rows, setRows] = useState<Chunk[]>([])
  useEffect(() => { api.get<Chunk[]>(`/api/company/knowledge/${doc.id}/chunks`).then(setRows) }, [doc.id])
  return (
    <Modal title={`청크 보기 — ${doc.title}`} onClose={onClose}>
      <p className="small muted" style={{ marginTop: 0 }}>각 청크 앞에 '문서 제목 › 소제목'을 붙여 맥락을 보존한 채 임베딩합니다.</p>
      {rows.map((c) => (
        <div className="chunk" key={c.id}>
          <div className="ch"><Badge tone="blue">#{c.seq + 1}</Badge>{c.meta.page && <Badge>p.{c.meta.page}</Badge>}{c.meta.section && <Badge tone="outline">{c.meta.section}</Badge>}{c.meta.type === 'image' && <Badge tone="warn">이미지 메타데이터</Badge>}<span className="spacer" /><span className="small muted">{c.text.length}자</span></div>
          {c.text}
        </div>
      ))}
    </Modal>
  )
}

function CaptionModal({ doc, onClose, onSaved }: { doc: Doc; onClose: () => void; onSaved: () => void }) {
  const [caption, setCaption] = useState(doc.image_caption ?? '')
  const [tags, setTags] = useState(doc.tags ?? '')
  const toast = useToast()
  const save = async () => { await api.put(`/api/company/knowledge/${doc.id}/caption`, { image_caption: caption, tags }); toast('설명을 저장하고 다시 임베딩했습니다.'); onSaved() }
  return (
    <Modal title={`이미지 설명 수정 — ${doc.title}`} onClose={onClose}>
      <div className="row" style={{ alignItems: 'flex-start', gap: 16 }}>
        {doc.file_url && <img src={doc.file_url} alt="" style={{ width: 220, borderRadius: 8, border: '1px solid var(--border)' }} />}
        <div className="stack" style={{ flex: 1, gap: 10 }}>
          <textarea className="textarea" style={{ minHeight: 140 }} value={caption} onChange={(e) => setCaption(e.target.value)} />
          <input className="input" placeholder="태그" value={tags} onChange={(e) => setTags(e.target.value)} />
          <div className="row"><span className="spacer" /><button className="btn primary" onClick={save}>저장 (재임베딩)</button></div>
        </div>
      </div>
    </Modal>
  )
}
