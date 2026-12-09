import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import type { Message } from '../../api/types'
import { Badge, Icon, PageHead, useToast } from '../../components/ui'
import { go } from '../../lib/router'
import MessageList from './MessageList'

interface ConvItem { id: number; title: string; company_name: string; updated_at: string; last_message: string }
interface Conv { id: number; title: string; company: { id: number; name: string; category: string; phone: string; tools: string[] }; messages: Message[] }

// 데모 업종별 예시 질문 (업체가 직접 '추천 질문'을 등록하게 할지는 논의 포인트)
const EXAMPLES: Record<string, string[]> = {
  '가전 AS': ['세탁기에 OE 가 떠요', '출장비 얼마예요?', '배수 필터 어디 있어요?'],
  '의료': ['토요일에도 진료하나요?', '스케일링 보험 되나요?', '임플란트 후 술 마셔도 돼요?'],
  '통신': ['공유기에 빨간불이 들어와요', '와이파이 비밀번호 바꾸는 법', '약정 중 해지하면 위약금 있나요?'],
}
const BOOKING_EXAMPLES = ['예약 가능한 시간 알려주세요', '내일 오후 3시 예약해 주세요', '내 예약 확인']
// 고객에게 보여 줄 도구 안내. 매뉴얼 검색은 기본 기능이라 표시하지 않는다.
const CUSTOMER_TOOL: Record<string, string> = { analyze_image: '📷 사진 상담 가능', booking: '📅 예약 가능' }

export default function Chat({ convId }: { convId: number | null }) {
  const [list, setList] = useState<ConvItem[]>([])
  const [conv, setConv] = useState<Conv | null>(null)
  const [text, setText] = useState('')
  const [image, setImage] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [editId, setEditId] = useState<number | null>(null)
  const [editTitle, setEditTitle] = useState('')
  const bodyRef = useRef<HTMLDivElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const toast = useToast()

  const loadList = () => api.get<ConvItem[]>('/api/customer/conversations').then((r) => {
    setList(r)
    if (!convId && r.length) go(`/customer/chat/${r[0].id}`)
  })
  useEffect(() => { loadList() }, [])
  useEffect(() => { if (convId) api.get<Conv>(`/api/customer/conversations/${convId}`).then(setConv).catch(() => setConv(null)); else setConv(null) }, [convId])
  useEffect(() => { bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight }) }, [conv?.messages.length, busy])

  const send = async (override?: string) => {
    const t = (override ?? text).trim()
    if (!conv || busy || (!t && !image)) return
    const fd = new FormData()
    fd.append('text', t)
    if (image) fd.append('image', image)
    const temp: Message = { id: -Date.now(), role: 'user', content: t, image_url: image ? URL.createObjectURL(image) : null, trace: [], sources: [], created_at: new Date().toTimeString().replace(/^/, '0000-00-00 ') }
    setConv({ ...conv, messages: [...conv.messages, temp] })
    setText(''); setImage(null); if (fileRef.current) fileRef.current.value = ''
    setBusy(true)
    try {
      await api.post<Message>(`/api/customer/conversations/${conv.id}/messages`, fd)
      setConv(await api.get<Conv>(`/api/customer/conversations/${conv.id}`))
      loadList()
    } catch (e) { toast((e as Error).message, true) } finally { setBusy(false) }
  }

  const remove = async (id: number) => {
    if (!confirm('이 상담 내역을 삭제할까요?')) return
    await api.del(`/api/customer/conversations/${id}`)
    const r = await api.get<ConvItem[]>('/api/customer/conversations'); setList(r)
    if (id === convId) go(r.length ? `/customer/chat/${r[0].id}` : '/customer/chat')
  }

  const startEdit = (c: ConvItem) => { setEditId(c.id); setEditTitle(c.title) }
  const saveEdit = async () => {
    const id = editId, t = editTitle.trim()
    setEditId(null)
    if (id == null || !t || t === list.find((c) => c.id === id)?.title) return
    try {
      await api.patch(`/api/customer/conversations/${id}`, { title: t })
      setList((l) => l.map((c) => (c.id === id ? { ...c, title: t } : c)))
      setConv((v) => (v && v.id === id ? { ...v, title: t } : v))
    } catch (e) { toast((e as Error).message, true) }
  }

  const canImage = conv?.company.tools.includes('analyze_image')
  return (
    <>
      <PageHead crumb="고객 상담 › 상담 채팅" title="상담 채팅" right={<button className="btn navy-line" onClick={() => go('/customer/companies')}>+ 다른 업체와 새 상담</button>} />
      <div className="chat-layout">
        <div className="card chat-side">
          <div className="head"><b>채팅 내역</b><span className="spacer" /><span className="small muted">{list.length}건</span></div>
          <div className="list">
            {list.map((c) => (
              <div key={c.id} className={`conv-item ${c.id === convId ? 'on' : ''}`} onClick={() => go(`/customer/chat/${c.id}`)}>
                <div className="row"><span className="co">{c.company_name}</span><span className="spacer" /><span className="small muted">{c.updated_at.slice(5, 16)}</span></div>
                {editId === c.id ? (
                  <input className="input ti-edit" autoFocus value={editTitle} maxLength={50}
                    onClick={(e) => e.stopPropagation()} onChange={(e) => setEditTitle(e.target.value)} onBlur={saveEdit}
                    onKeyDown={(e) => {
                      if (e.nativeEvent.isComposing) return
                      if (e.key === 'Enter') saveEdit()
                      else if (e.key === 'Escape') setEditId(null)
                    }} />
                ) : (
                  <div className="row ti-row">
                    <div className="ti">{c.title}</div>
                    <span className="conv-actions">
                      <button className="icon-btn" title="제목 변경" aria-label="제목 변경" onClick={(e) => { e.stopPropagation(); startEdit(c) }}><Icon name="edit" /></button>
                      <button className="icon-btn danger" title="삭제" aria-label="삭제" onClick={(e) => { e.stopPropagation(); remove(c.id) }}><Icon name="trash" /></button>
                    </span>
                  </div>
                )}
                <div className="la">{c.last_message}</div>
              </div>
            ))}
            {!list.length && <div className="empty">상담 내역이 없습니다.<br /><a style={{ cursor: 'pointer' }} onClick={() => go('/customer/companies')}>업체를 선택해 상담을 시작하세요</a></div>}
          </div>
        </div>
        <div className="card chat-main">
          {conv ? <>
            <div className="chat-head">
              <span className="avatar">{conv.company.name[0]}</span>
              <div><b>{conv.company.name}</b> <Badge tone="blue">{conv.company.category}</Badge><div className="small muted">AI 상담원</div></div>
              <span className="spacer" />
              {conv.company.tools.filter((t) => CUSTOMER_TOOL[t]).map((t) => <Badge key={t} tone="outline">{CUSTOMER_TOOL[t]}</Badge>)}
            </div>
            <div className="chat-body" ref={bodyRef}>
              <MessageList messages={conv.messages} companyName={conv.company.name} />
              {busy && <div className="msg"><span className="avatar">{conv.company.name[0]}</span><div className="bubble typing">질문을 판단하고 필요한 도구를 호출하는 중</div></div>}
            </div>
            <div className="att-preview">
              {image ? <><img src={URL.createObjectURL(image)} alt="" />{image.name}<button className="btn sm" onClick={() => { setImage(null); if (fileRef.current) fileRef.current.value = '' }}>빼기</button></>
                : <span className="row wrap" style={{ gap: 4 }}><span className="muted">예시:</span>
                  {[...(EXAMPLES[conv.company.category] ?? []), ...(conv.company.tools.includes('booking') ? BOOKING_EXAMPLES : [])].map((ex) => <button key={ex} className="btn sm" onClick={() => send(ex)} disabled={busy}>{ex}</button>)}</span>}
            </div>
            <div className="chat-input">
              <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => setImage(e.target.files?.[0] ?? null)} />
              <button className="btn" title={canImage ? '이미지 첨부' : '이 업체는 이미지 인식을 사용하지 않습니다 (첨부는 가능)'} onClick={() => fileRef.current?.click()}>📎 사진</button>
              <textarea value={text} placeholder="메시지를 입력하세요 (Enter 전송, Shift+Enter 줄바꿈)" onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() } }} />
              <button className="btn primary" disabled={busy || (!text.trim() && !image)} onClick={() => send()}>전송</button>
            </div>
          </> : <div className="empty" style={{ margin: 'auto' }}>왼쪽에서 상담을 고르거나 새 상담을 시작하세요.</div>}
        </div>
      </div>
    </>
  )
}
