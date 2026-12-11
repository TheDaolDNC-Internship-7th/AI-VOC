import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import { Badge, Modal, PageHead, Tabs, useToast } from '../../components/ui'
import { ymd } from '../../lib/format'

interface Doc { id: number; title: string; kind: 'text' | 'pdf' | 'image'; filename: string | null; file_url: string | null; image_caption: string | null; tags: string | null; status: string; chunk_count: number; error: string | null; created_at: string; progress: string | null; review_count: number }
interface Chunk { id: number; seq: number; chunk_type: 'text' | 'table' | 'image'; text: string; meta: { type?: string; page?: number; section?: string; image?: string; caption?: string; note?: string; tags?: string } }
interface ReviewItem { page: number; image: string | null; word: string; ocr: string; context: string; draft: string; seen: boolean }
interface Hit { doc_title: string; score: number; vector: number; keyword: number; text: string; meta: Chunk['meta'] }

const KIND: Record<string, [string, string]> = { text: ['텍스트', 'blue'], pdf: ['PDF/HWP', ''], image: ['이미지', 'warn'] }

export default function Knowledge() {
  const [docs, setDocs] = useState<Doc[]>([])
  const [viewing, setViewing] = useState<Doc | null>(null)
  const [editing, setEditing] = useState<Doc | null>(null)
  const [reviewing, setReviewing] = useState<Doc | null>(null)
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
  // 등록 실패(임베딩 서버 일시 오류 등) 문서를 올린 파일 그대로 다시 처리. 비전 모델 결과가 있으면 재사용한다.
  const reindex = async (d: Doc) => {
    await api.post(`/api/company/knowledge/${d.id}/reindex`); toast(`'${d.title}' 을(를) 다시 색인합니다.`); load()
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
                    : d.status === 'processing' ? <Badge tone="warn">처리 중{d.progress ? ` · ${d.progress}` : '…'}</Badge>
                    : <Badge tone="err">{d.error ?? '오류'}</Badge>}</td>
                  <td><div className="row" style={{ justifyContent: 'center' }}>
                    <button className="btn sm" disabled={d.status === 'processing'} onClick={() => setViewing(d)}>청크 보기</button>
                    {d.review_count > 0 && d.status === 'ready' && <button className="btn sm" title="스캔 쪽에서 모델 결과와 OCR이 다른 단어" onClick={() => setReviewing(d)}>검토 {d.review_count}건</button>}
                    {d.status === 'error' && <button className="btn sm" title="올린 파일 그대로 다시 처리합니다 (비전 모델 결과가 있으면 재사용)" onClick={() => reindex(d)}>다시 색인</button>}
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
      {reviewing && <ReviewModal doc={reviewing} onClose={() => setReviewing(null)} onSaved={() => { setReviewing(null); load() }} />}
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
          <input ref={ref} type="file" accept=".txt,.md,.pdf,.hwp,.hwpx,.png,.jpg,.jpeg,.webp" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <div className="hint">지원: .txt .md .pdf .hwp .hwpx .png .jpg .webp · 최대 20MB · HWP 변환에는 LibreOffice 필요</div>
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
        <b>추출 안내</b> — PDF는 쪽마다 비전 모델이 표·제목 구조까지 읽어 정리합니다(RunPod 사용 시, 한 쪽에 약 5초). 스캔된 쪽은 글자 인식(OCR) 결과와 다른 단어를 '검토' 목록으로 보여 주니 원본과 비교해 확인하세요. 로컬 모델에서는 내장 글자를 읽고 글자가 없거나 깨진 쪽만 OCR로 읽습니다. 그림 메모는 '청크 보기'에서 추가할 수 있습니다.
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
  const [notes, setNotes] = useState<Record<number, string>>({})
  const [tags, setTags] = useState<Record<number, string>>({})
  const toast = useToast()
  useEffect(() => { api.get<Chunk[]>(`/api/company/knowledge/${doc.id}/chunks`).then(setRows) }, [doc.id])
  const saveImageNote = async (chunk: Chunk) => {
    const note = notes[chunk.id] ?? chunk.meta.note ?? ''
    const tagText = tags[chunk.id] ?? chunk.meta.tags ?? ''
    try {
      await api.put(`/api/company/knowledge/${doc.id}/chunks/${chunk.id}/note`, { note, tags: tagText })
      setRows((current) => current.map((item) => item.id === chunk.id
        ? { ...item, text: [item.text.split('\n')[0], item.meta.caption ?? '', note, tagText ? `태그: ${tagText}` : ''].filter(Boolean).join('\n'), meta: { ...item.meta, note, tags: tagText } }
        : item))
      toast('이미지 메모를 저장하고 다시 임베딩했습니다.')
    } catch (e) { toast((e as Error).message, true) }
  }
  return (
    <Modal title={`청크 보기 — ${doc.title}`} onClose={onClose}>
      <p className="small muted" style={{ marginTop: 0 }}>각 청크 앞에 '문서 제목 › 소제목'을 붙여 맥락을 보존한 채 임베딩합니다. 그림 설명이 든 청크에는 그 쪽 이미지가 붙어 상담 답변 근거에 함께 보입니다.</p>
      {rows.map((c) => (
        <div className="chunk" key={c.id}>
          <div className="ch"><Badge tone="blue">#{c.seq + 1}</Badge><Badge tone={c.chunk_type === 'image' ? 'warn' : c.chunk_type === 'table' ? 'ok' : 'blue'}>{c.chunk_type === 'image' ? '이미지' : c.chunk_type === 'table' ? '표' : '텍스트'}</Badge>{c.meta.page && <Badge>p.{c.meta.page}</Badge>}{c.meta.section && <Badge tone="outline">{c.meta.section}</Badge>}<span className="spacer" /><span className="small muted">{c.text.length}자</span></div>
          {c.chunk_type === 'image' && c.meta.image && <img src={`/api/files/${c.meta.image}`} alt="문서 이미지" style={{ display: 'block', maxWidth: '100%', maxHeight: 300, objectFit: 'contain', margin: '10px 0' }} />}
          {c.chunk_type !== 'image' && c.meta.image && <a href={`/api/files/${c.meta.image}`} target="_blank" rel="noreferrer" title="그림이 있는 쪽 이미지 (상담 답변 근거에 함께 보임)">
            <img src={`/api/files/${c.meta.image}`} alt="그림이 있는 쪽" style={{ display: 'block', height: 120, objectFit: 'contain', margin: '6px 0', border: '1px solid var(--border)', borderRadius: 4 }} /></a>}
          {c.chunk_type === 'image' && <div className="stack" style={{ margin: '10px 0' }}>
            <textarea className="textarea" placeholder="이미지 메모: 이 그림에서 찾아야 할 내용이나 업체별 의미" value={notes[c.id] ?? c.meta.note ?? ''} onChange={(e) => setNotes((current) => ({ ...current, [c.id]: e.target.value }))} />
            <input className="input" placeholder="태그 (쉼표 구분)" value={tags[c.id] ?? c.meta.tags ?? ''} onChange={(e) => setTags((current) => ({ ...current, [c.id]: e.target.value }))} />
            <div className="row"><span className="spacer" /><button className="btn sm primary" onClick={() => saveImageNote(c)}>메모 저장 · 재임베딩</button></div>
          </div>}
          {c.text}
        </div>
      ))}
    </Modal>
  )
}

function ReviewModal({ doc, onClose, onSaved }: { doc: Doc; onClose: () => void; onSaved: () => void }) {
  const [items, setItems] = useState<ReviewItem[] | null>(null)
  const [fix, setFix] = useState<Record<string, string>>({})     // key = 쪽:단어, 값이 비어 있으면 '맞음'
  const [seen, setSeen] = useState<Set<number>>(new Set())        // 열어 본 쪽 — 반영은 이 쪽들만
  const [page, setPage] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const dirty = useRef(false)                                      // 중간 저장 뒤 바뀐 게 있는지
  const toast = useToast()
  const key = (r: { page: number; word: string }) => `${r.page}:${r.word}`
  useEffect(() => {
    api.get<ReviewItem[]>(`/api/company/knowledge/${doc.id}/review`).then((rows) => {
      // 중간 저장한 값·본 쪽을 채우고, 아직 안 본 첫 쪽부터 연다
      setItems(rows)
      setFix(Object.fromEntries(rows.filter((r) => r.draft).map((r) => [key(r), r.draft])))
      const all = [...new Set(rows.map((r) => r.page))]
      const done = new Set(all.filter((p) => rows.filter((r) => r.page === p).every((r) => r.seen)))
      setSeen(done)
      setPage(all.find((p) => !done.has(p)) ?? all[0] ?? null)
    })
  }, [doc.id])
  useEffect(() => {      // 쪽을 열면 '본 쪽'으로 표시
    if (page == null || seen.has(page)) return
    setSeen((cur) => new Set(cur).add(page)); dirty.current = true
  }, [page])
  const pages = [...new Set((items ?? []).map((r) => r.page))]
  const shown = (items ?? []).filter((r) => r.page === page)
  const image = shown.find((r) => r.image)?.image
  const pending = pages.filter((p) => !seen.has(p)).length
  const saveDraft = async () => {
    const body = { items: (items ?? []).map((r) => ({ page: r.page, word: r.word, fix: (fix[key(r)] ?? '').trim(), seen: seen.has(r.page) })) }
    await api.put(`/api/company/knowledge/${doc.id}/review/draft`, body)
    dirty.current = false
  }
  const pause = async () => {
    setBusy(true)
    try { await saveDraft(); toast('중간 저장했습니다. 다음에 열면 이어서 검토합니다.') }
    catch (e) { toast((e as Error).message, true) } finally { setBusy(false) }
  }
  // 닫을 때(바깥 클릭·ESC 포함) 바뀐 게 있으면 자동으로 중간 저장
  const close = async () => {
    if (dirty.current && items?.length) {
      try { await saveDraft(); toast('검토 내용을 중간 저장했습니다.') } catch (e) { toast((e as Error).message, true) }
    }
    onClose()
  }
  const save = async () => {
    if (pending && !confirm(`아직 안 본 쪽이 ${pending}개 있습니다. 본 쪽만 반영하고 나머지는 다음에 이어서 할까요?`)) return
    setBusy(true)
    try {
      await saveDraft()     // 안 본 쪽의 입력값도 남겨 둔다
      const decisions = (items ?? []).filter((r) => seen.has(r.page))
        .map((r) => ({ page: r.page, word: r.word, fix: (fix[key(r)] ?? '').trim() }))
      const res = await api.post<{ reindexing: boolean; review_count: number }>(`/api/company/knowledge/${doc.id}/review`, { decisions })
      toast(res.reindexing ? '고친 단어를 반영해 다시 색인하고 있습니다.' : res.review_count ? `반영했습니다. 남은 검토 ${res.review_count}건` : '검토를 마쳤습니다.')
      onSaved()
    } catch (e) { toast((e as Error).message, true) } finally { setBusy(false) }
  }
  return (
    <Modal title={`검토 — ${doc.title}`} onClose={close} width={1000}>
      <p className="small muted" style={{ marginTop: 0 }}>스캔된 쪽에서 비전 모델이 옮긴 단어 중 글자 인식(OCR) 결과에 없는 단어입니다. 원본 쪽 이미지와 비교해 틀린 단어만 고쳐 쓰세요. 비워 두면 '맞음'으로 처리합니다. 표시된 단어의 절반 가까이는 OCR 쪽 오류라 그대로 두면 됩니다. 중간에 닫아도 입력한 내용은 저장되어 다음에 이어서 할 수 있습니다.</p>
      {!items ? <div className="empty">불러오는 중…</div> : !items.length ? <div className="empty">검토할 단어가 없습니다.</div> : <>
        <div className="row" style={{ flexWrap: 'wrap', gap: 6, marginBottom: 10 }}>
          {pages.map((p) => <button key={p} className={`btn sm${p === page ? ' primary' : ''}`} onClick={() => setPage(p)}>
            {seen.has(p) && p !== page ? '✓ ' : ''}{p}쪽 ({items.filter((r) => r.page === p).length})</button>)}
        </div>
        <div className="row" style={{ alignItems: 'flex-start', gap: 16 }}>
          {image && <a href={`/api/files/${image}`} target="_blank" rel="noreferrer" style={{ flex: '0 0 46%' }}>
            <img src={`/api/files/${image}`} alt={`${page}쪽 원본`} style={{ width: '100%', border: '1px solid var(--border)', borderRadius: 6 }} /></a>}
          <div className="stack" style={{ flex: 1, gap: 8 }}>
            {shown.map((r) => (
              <div className="chunk" key={key(r)} style={{ whiteSpace: 'normal' }}>
                <div className="ch"><b>{r.word}</b>{r.ocr && <Badge tone="outline">OCR: {r.ocr}</Badge>}</div>
                {r.context && <div className="small muted" style={{ marginBottom: 6 }}>{r.context}</div>}
                <div className="row">
                  <input className="input" style={{ flex: 1 }} placeholder="맞으면 비워 두세요 · 틀리면 원본대로 고쳐 쓰기" value={fix[key(r)] ?? ''}
                    onChange={(e) => { dirty.current = true; setFix((cur) => ({ ...cur, [key(r)]: e.target.value })) }} />
                  {r.ocr && <button className="btn sm" onClick={() => { dirty.current = true; setFix((cur) => ({ ...cur, [key(r)]: r.ocr })) }}>OCR 값 쓰기</button>}
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="row mt-16"><span className="small muted">본 쪽 {pages.length - pending}/{pages.length} · 고친 단어 {Object.values(fix).filter((v) => v.trim()).length}개 · 전체 {items.length}개</span><span className="spacer" />
          <button className="btn" disabled={busy} onClick={pause}>중간 저장</button>
          <button className="btn primary" disabled={busy} onClick={save}>{busy ? '저장 중…' : pending ? `본 쪽만 반영 (${pages.length - pending}쪽)` : '검토 완료 (고친 단어 반영·재색인)'}</button></div>
      </>}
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
