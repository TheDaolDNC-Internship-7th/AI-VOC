import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../../api/client'
import type { Message } from '../../api/types'
import type { Account } from '../../components/AccountMenu'
import PromptBox from '../../components/PromptBox'
import { Icon, useToast } from '../../components/ui'
import { go } from '../../lib/router'
import type { PublicCompany } from '../../lib/routerAgent'
import MessageList from '../customer/MessageList'
import { handoffKey } from './RouterChat'

interface Conv { id: number; title: string; company: { id: number; name: string; category: string; phone: string; tools: string[] }; messages: Message[] }

/** 비회원 상담 내용: 서버에 저장하지 않고 이 탭(sessionStorage)에만 둔다. 탭을 닫거나 로그인하면 사라진다. */
const guestKey = (companyId: number) => `voc.guest.${companyId}`
const loadGuest = (companyId: number | null): Message[] => {
  if (!companyId) return []
  try { return JSON.parse(sessionStorage.getItem(guestKey(companyId)) || '[]') } catch { return [] }
}
const saveGuest = (companyId: number, list: Message[]) =>
  sessionStorage.setItem(guestKey(companyId), JSON.stringify(list.map((m) => ({ ...m, image_url: null }))))  // 첨부 미리보기 주소는 탭 안에서만 유효

const nowTs = () => { const d = new Date(); return `0000-00-00 ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}` }

/** 업체 AI 상담원 채팅. companyId = 새 상담(첫 메시지를 보낼 때 대화가 만들어짐), convId = 저장된 상담.
 *  비로그인이면 비회원 상담: 서버에 저장하지 않고 이전 대화를 매번 함께 보낸다 (POST /api/public/companies/{id}/chat). */
export default function CompanyChat({ companyId, convId, companies, account, onSent }: {
  companyId: number | null; convId: number | null; companies: PublicCompany[]; account: Account; onSent: () => void
}) {
  const [conv, setConv] = useState<Conv | null>(null)
  const [pending, setPending] = useState<Message[]>([])
  const [guestMsgs, setGuestMsgs] = useState<Message[]>(() => (account.user ? [] : loadGuest(companyId)))
  const [text, setText] = useState(() => {
    if (!companyId) return ''
    const v = sessionStorage.getItem(handoffKey(companyId)) ?? ''
    sessionStorage.removeItem(handoffKey(companyId))
    return v
  })
  const [image, setImage] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [missing, setMissing] = useState(false)
  const bodyRef = useRef<HTMLDivElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const toast = useToast()
  const user = account.user
  const imageUrl = useMemo(() => (image ? URL.createObjectURL(image) : ''), [image])

  useEffect(() => {
    if (!convId) return
    if (!user) { setMissing(true); return }
    api.get<Conv>(`/api/customer/conversations/${convId}`).then(setConv).catch(() => setMissing(true))
  }, [convId, user?.id])

  // 비회원으로 상담하다 로그인하면, 비회원 대화는 옮기지 않고 새 상담으로 시작한다.
  useEffect(() => {
    if (!user || !companyId || !sessionStorage.getItem(guestKey(companyId))) return
    sessionStorage.removeItem(guestKey(companyId))
    setGuestMsgs([])
    toast('로그인했어요. 비회원 상담 내용은 옮겨지지 않고 새 상담으로 시작합니다.')
  }, [user?.id, companyId, toast])

  const pub = companies.find((c) => c.id === (conv?.company.id ?? companyId))
  const name = conv?.company.name ?? pub?.name ?? ''
  const category = conv?.company.category ?? pub?.category ?? ''
  const tools = conv?.company.tools ?? pub?.tools ?? []
  const greeting: Message = { id: 0, role: 'assistant', content: pub?.greeting || `안녕하세요, ${name} AI 상담원입니다. 무엇을 도와드릴까요?`, trace: [], sources: [], created_at: '' }
  const messages = [...(conv ? conv.messages : [greeting, ...(user ? [] : guestMsgs)]), ...pending]
  useEffect(() => { bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight, behavior: 'smooth' }) }, [messages.length, busy])

  const clearImage = () => { setImage(null); if (fileRef.current) fileRef.current.value = '' }

  const sendGuest = async (t: string) => {
    if (!companyId) return
    const mine: Message = { id: -Date.now(), role: 'user', content: t, image_url: imageUrl || null, trace: [], sources: [], created_at: nowTs() }
    const fd = new FormData()
    fd.append('text', t)
    if (image) fd.append('image', image)
    // 이전 대화: 고객 말·답변 내용과, 답변이 추가 정보를 물었는지(trace)만 보낸다. 인사말은 빼고 보낸다.
    fd.append('history', JSON.stringify(guestMsgs.map((m) => ({ role: m.role, content: m.content, ...(m.role === 'assistant' ? { trace: m.trace } : {}) }))))
    setPending([mine])
    setText(''); clearImage(); setBusy(true)
    try {
      const reply = await api.post<Message>(`/api/public/companies/${companyId}/chat`, fd)
      const next = [...guestMsgs, mine, { ...reply, id: -Date.now() - 1, created_at: nowTs() }]
      setGuestMsgs(next); saveGuest(companyId, next); setPending([])
    } catch (e) { toast((e as Error).message, true); setPending([]); setText(t) } finally { setBusy(false) }
  }

  const send = async (override?: string) => {
    const t = (override ?? text).trim()
    if (busy || (!t && !image)) return
    if (!user) return sendGuest(t)
    const fd = new FormData()
    fd.append('text', t)
    if (image) fd.append('image', image)
    setPending([{ id: -Date.now(), role: 'user', content: t, image_url: imageUrl || null, trace: [], sources: [], created_at: nowTs() }])
    setText(''); clearImage(); setBusy(true)
    try {
      let cid = conv?.id
      if (!cid) cid = (await api.post<{ id: number }>('/api/customer/conversations', { company_id: companyId })).id
      await api.post<Message>(`/api/customer/conversations/${cid}/messages`, fd)
      onSent()
      if (conv) { setConv(await api.get<Conv>(`/api/customer/conversations/${cid}`)); setPending([]) }
      else go(`/chat/${cid}`)   // 새 상담은 저장된 대화 주소로 옮긴다 (사이드바 대화 기록에 생김)
    } catch (e) { toast((e as Error).message, true); setPending([]); setText(t) } finally { setBusy(false) }
  }

  if (missing) {
    return (
      <div className="conv"><div className="state-card">
        <Icon name="info" size={28} /><b>상담 내역을 볼 수 없어요</b>
        <span className="muted">로그인했는지, 내 상담이 맞는지 확인하세요.</span>
        <button className="btn" onClick={() => go('/')}><Icon name="home" size={15} />대문으로</button>
      </div></div>
    )
  }
  if (!name) return <div className="conv"><div className="state-card"><span className="spinner" />불러오는 중…</div></div>

  return (
    <div className="conv">
      <header className="conv-head">
        <b className="conv-title">{name}</b><span className="muted small">{category}</span>
      </header>
      <div className="conv-body" ref={bodyRef}>
        {!user && (
          <div className="inline-note">
            비회원 상담은 저장되지 않아요. 로그인하면 상담 내역이 남습니다.
            <button className="link-btn" onClick={account.onLogin}>로그인</button>
          </div>
        )}
        {user && user.role !== 'customer' && (
          <div className="inline-note">내부 상담입니다. 업체 상담 현황에 '내부'로 표시되고 대화 수 통계에서는 빠집니다.</div>
        )}
        <MessageList messages={messages} companyName={name} />
        {busy && <div className="msg"><div className="bubble typing-dots" aria-label="답변 준비 중"><i /><i /><i /></div></div>}
      </div>
      <div className="conv-input">
        {image && <div className="att-chip"><img src={imageUrl} alt="" /><span className="ellipsis">{image.name}</span><button className="icon-btn xs" aria-label="첨부 빼기" onClick={clearImage}><Icon name="x" size={14} /></button></div>}
        <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => setImage(e.target.files?.[0] ?? null)} />
        <PromptBox value={text} onChange={setText} onSubmit={() => send()} disabled={busy} canSubmit={!!text.trim() || !!image} autoFocus
          placeholder={`${name}에 문의할 내용을 입력하세요`}
          left={<button className="icon-btn" title={tools.includes('analyze_image') ? '사진 첨부' : '사진 첨부 (이 업체는 이미지 인식을 쓰지 않아요)'} aria-label="사진 첨부" onClick={() => fileRef.current?.click()}><Icon name="paperclip" size={18} /></button>} />
      </div>
    </div>
  )
}
