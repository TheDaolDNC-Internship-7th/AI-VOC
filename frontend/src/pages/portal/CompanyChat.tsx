import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../../api/client'
import type { Message } from '../../api/types'
import type { Account } from '../../components/AccountMenu'
import PromptBox from '../../components/PromptBox'
import { Icon, useToast } from '../../components/ui'
import { CompanyAvatar, OpenStatus } from '../../lib/brand'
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
  '의류 쇼핑몰': ['배송은 며칠 걸려요?', '사이즈 교환하고 싶어요', '반품 배송비는 얼마예요?'],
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
  const imageUrl = useMemo(() => (image ? URL.createObjectURL(image) : ''), [image])

  useEffect(() => {
    if (!convId) return
    if (user?.role !== 'customer') { setMissing(true); return }
    api.get<Conv>(`/api/customer/conversations/${convId}`).then(setConv).catch(() => setMissing(true))
  }, [convId, user?.role])

  const pub = companies.find((c) => c.id === (conv?.company.id ?? companyId))
  const id = conv?.company.id ?? companyId ?? 0
  const name = conv?.company.name ?? pub?.name ?? ''
  const category = conv?.company.category ?? pub?.category ?? ''
  const tools = conv?.company.tools ?? pub?.tools ?? []
  const greeting: Message = { id: 0, role: 'assistant', content: pub?.greeting || `안녕하세요, ${name} AI 상담원입니다. 무엇을 도와드릴까요?`, trace: [], sources: [], created_at: '' }
  const messages = [...(conv ? conv.messages : [greeting]), ...pending]
  useEffect(() => { bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight, behavior: 'smooth' }) }, [messages.length, busy])

  const clearImage = () => { setImage(null); if (fileRef.current) fileRef.current.value = '' }

  const send = async (override?: string) => {
    const t = (override ?? text).trim()
    if (busy || (!t && !image)) return
    if (!user) { toast('상담을 시작하려면 로그인하세요. 입력한 내용은 그대로 남아 있어요.'); account.onLogin(); return }
    if (user.role !== 'customer') { toast('상담은 고객 계정으로 로그인해야 할 수 있습니다.', true); return }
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
        <span className="muted">고객 계정으로 로그인했는지 확인하세요.</span>
        <button className="btn" onClick={() => go('/')}><Icon name="home" size={15} />대문으로</button>
      </div></div>
    )
  }
  if (!name) return <div className="conv"><div className="state-card"><span className="spinner" />불러오는 중…</div></div>

  const avatar = <CompanyAvatar id={id} category={category} size={32} />
  const examples = messages.length <= 1 && !text ? EXAMPLES[category] ?? [] : []
  return (
    <div className="conv">
      <header className="conv-head">
        <CompanyAvatar id={id} category={category} size={40} />
        <div className="grow">
          <div className="row"><b className="conv-title">{name}</b><span className="badge">{category}</span></div>
          <div className="row small muted conv-meta">
            <span className="row"><Icon name="bot" size={13} />AI 상담원</span>
            {pub && <OpenStatus c={pub} />}
            {pub?.phone && <span className="row"><Icon name="phone" size={13} />{pub.phone}</span>}
          </div>
        </div>
        {tools.includes('analyze_image') && <span className="feat"><Icon name="image" size={13} />사진 상담 가능</span>}
      </header>
      <div className="conv-body" ref={bodyRef}>
        {!user && (
          <div className="inline-note"><Icon name="info" size={15} />로그인 없이 둘러볼 수 있어요. 메시지를 보내면 로그인 후 상담이 저장됩니다.</div>
        )}
        <MessageList messages={messages} companyName={name} avatar={avatar} />
        {busy && <div className="msg">{avatar}<div className="bubble typing-dots" aria-label="답변 준비 중"><i /><i /><i /></div></div>}
      </div>
      <div className="conv-input">
        {examples.length > 0 && <div className="suggest left">{examples.map((ex) => <button key={ex} className="chip sm" onClick={() => send(ex)} disabled={busy}>{ex}</button>)}</div>}
        {image && <div className="att-chip"><img src={imageUrl} alt="" /><span className="ellipsis">{image.name}</span><button className="icon-btn xs" aria-label="첨부 빼기" onClick={clearImage}><Icon name="x" size={14} /></button></div>}
        <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => setImage(e.target.files?.[0] ?? null)} />
        <PromptBox value={text} onChange={setText} onSubmit={() => send()} disabled={busy} canSubmit={!!text.trim() || !!image} autoFocus
          placeholder={`${name}에 문의할 내용을 입력하세요`}
          footer={user ? undefined : <>보내려면 로그인이 필요해요</>}
          left={<button className="icon-btn" title={tools.includes('analyze_image') ? '사진 첨부' : '사진 첨부 (이 업체는 이미지 인식을 쓰지 않아요)'} aria-label="사진 첨부" onClick={() => fileRef.current?.click()}><Icon name="paperclip" size={18} /></button>} />
      </div>
    </div>
  )
}
