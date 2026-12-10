import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import type { Message } from '../../api/types'
import type { Account } from '../../components/AccountMenu'
import PromptBox from '../../components/PromptBox'
import { useToast } from '../../components/ui'
import { go } from '../../lib/router'
import type { PublicCompany } from '../../lib/routerAgent'
import MessageList from '../customer/MessageList'
import { handoffKey } from './RouterChat'

interface Conv { id: number; title: string; company: { id: number; name: string; category: string; phone: string; tools: string[] }; messages: Message[] }

// 데모 업종별 예시 질문 (업체가 직접 '추천 질문'을 등록하게 할지는 논의 포인트)
const EXAMPLES: Record<string, string[]> = {
  '가전 AS': ['세탁기에 OE 가 떠요', '출장비 얼마예요?', '배수 필터 어디 있어요?'],
  '의료': ['토요일에도 진료하나요?', '스케일링 보험 되나요?', '임플란트 후 술 마셔도 돼요?'],
  '통신': ['공유기에 빨간불이 들어와요', '와이파이 비밀번호 바꾸는 법', '약정 중 해지하면 위약금 있나요?'],
}
const nowTs = () => { const d = new Date(); return `0000-00-00 ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}` }

/** 업체 AI 상담원 채팅. companyId = 새 상담(첫 메시지를 보낼 때 대화가 만들어짐), convId = 저장된 상담. */
export default function CompanyChat({ companyId, convId, companies, account, onSent }: {
  companyId: number | null; convId: number | null; companies: PublicCompany[]; account: Account; onSent: () => void
}) {
  const [conv, setConv] = useState<Conv | null>(null)
  const [pending, setPending] = useState<Message[]>([])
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

  useEffect(() => {
    if (!convId) return
    if (user?.role !== 'customer') { setMissing(true); return }
    api.get<Conv>(`/api/customer/conversations/${convId}`).then(setConv).catch(() => setMissing(true))
  }, [convId, user?.role])

  const pub = companies.find((c) => c.id === (conv?.company.id ?? companyId))
  const name = conv?.company.name ?? pub?.name ?? ''
  const category = conv?.company.category ?? pub?.category ?? ''
  const greeting: Message = { id: 0, role: 'assistant', content: pub?.greeting || `안녕하세요, ${name} AI 상담원입니다. 무엇을 도와드릴까요?`, trace: [], sources: [], created_at: '' }
  const messages = [...(conv ? conv.messages : [greeting]), ...pending]
  useEffect(() => { bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight }) }, [messages.length, busy])

  const clearImage = () => { setImage(null); if (fileRef.current) fileRef.current.value = '' }

  const send = async (override?: string) => {
    const t = (override ?? text).trim()
    if (busy || (!t && !image)) return
    if (!user) { toast('상담을 시작하려면 로그인하세요. 입력한 내용은 그대로 남아 있습니다.'); account.onLogin(); return }
    if (user.role !== 'customer') { toast('상담은 고객 계정으로 로그인해야 할 수 있습니다.', true); return }
    const fd = new FormData()
    fd.append('text', t)
    if (image) fd.append('image', image)
    setPending([{ id: -Date.now(), role: 'user', content: t, image_url: image ? URL.createObjectURL(image) : null, trace: [], sources: [], created_at: nowTs() }])
    setText(''); clearImage(); setBusy(true)
    try {
      let id = conv?.id
      if (!id) id = (await api.post<{ id: number }>('/api/customer/conversations', { company_id: companyId })).id
      await api.post<Message>(`/api/customer/conversations/${id}/messages`, fd)
      onSent()
      if (conv) { setConv(await api.get<Conv>(`/api/customer/conversations/${id}`)); setPending([]) }
      else go(`/chat/${id}`)   // 새 상담은 저장된 대화 주소로 옮긴다 (사이드바 대화 기록에 생김)
    } catch (e) { toast((e as Error).message, true); setPending([]); setText(t) } finally { setBusy(false) }
  }

  if (missing) return <div className="conv"><div className="empty" style={{ margin: 'auto' }}>상담 내역을 볼 수 없습니다. 고객 계정으로 로그인했는지 확인하세요.<br /><a style={{ cursor: 'pointer' }} onClick={() => go('/')}>대문으로</a></div></div>
  if (!name) return <div className="conv"><div className="empty" style={{ margin: 'auto' }}>불러오는 중…</div></div>

  const examples = messages.length <= 1 && !text ? EXAMPLES[category] ?? [] : []
  return (
    <div className="conv">
      <div className="conv-brand company">{name}<span className="cat">{category}</span></div>
      <div className="conv-body" ref={bodyRef}>
        <MessageList messages={messages} companyName={name} />
        {busy && <div className="msg"><span className="avatar">{name[0]}</span><div className="bubble typing">답변을 준비하는 중</div></div>}
      </div>
      <div className="conv-input">
        {examples.length > 0 && <div className="examples">{examples.map((ex) => <button key={ex} className="choice" onClick={() => send(ex)} disabled={busy}>{ex}</button>)}</div>}
        {image && <div className="att-chip"><img src={URL.createObjectURL(image)} alt="" />{image.name}<button className="link-btn" onClick={clearImage}>빼기</button></div>}
        <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => setImage(e.target.files?.[0] ?? null)} />
        <PromptBox value={text} onChange={setText} onSubmit={() => send()} disabled={busy} canSubmit={!!text.trim() || !!image} autoFocus
          placeholder={user ? '메시지를 입력하세요' : '메시지를 입력하세요 (보내려면 로그인)'}
          left={<button className="attach" title="사진 첨부" aria-label="사진 첨부" onClick={() => fileRef.current?.click()}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="m21 12-8.5 8.5a5 5 0 0 1-7-7L14 5a3.3 3.3 0 0 1 4.7 4.7l-8.5 8.5a1.7 1.7 0 0 1-2.4-2.4L15.5 8" /></svg>
          </button>} />
      </div>
    </div>
  )
}
