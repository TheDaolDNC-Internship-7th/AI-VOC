import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../../api/client'
import type { Card, Message } from '../../api/types'
import type { Account } from '../../components/AccountMenu'
import { AnswerWaiting, nearBottom, useAnswerProgress } from '../../components/AnswerProgress'
import AsIntakeModal from '../../components/AsIntakeModal'
import PromptBox from '../../components/PromptBox'
import { Icon, useToast } from '../../components/ui'
import { go } from '../../lib/router'
import type { PublicCompany } from '../../lib/routerAgent'
import MessageList from '../customer/MessageList'

interface Conv { id: number; title: string; company: { id: number; name: string; category: string; phone: string; tools: string[] }; messages: Message[] }

const nowTs = () => { const d = new Date(); return `0000-00-00 ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}` }

/** 업체 AI 상담원 채팅. companyId = 새 상담(첫 메시지를 보낼 때 대화가 만들어짐), convId = 저장된 상담.
 *  비로그인이면 비회원 상담: 서버에 저장하지 않고 이전 대화를 매번 함께 보낸다 (POST /api/public/companies/{id}/chat).
 *  답변은 스트리밍(?stream=1)으로 받아 글자가 생기는 대로 보여 준다. 화면을 떠나면 받기를 멈춘다(저장 상담은 서버가 끝까지 만들어 저장). */
export default function CompanyChat({ companyId, convId, companies, account, onSent }: {
  companyId: number | null; convId: number | null; companies: PublicCompany[]; account: Account; onSent: () => void
}) {
  const [conv, setConv] = useState<Conv | null>(null)
  const [pending, setPending] = useState<Message[]>([])
  const [guestMsgs, setGuestMsgs] = useState<Message[]>([])
  const [text, setText] = useState('')
  const [image, setImage] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const prog = useAnswerProgress()  // 답변 대기 단계 (질문 이해 → 매뉴얼 검색 → 답변 작성)와 받는 중인 답변 글자
  const abortRef = useRef<AbortController | null>(null)
  const [missing, setMissing] = useState(false)
  const [intake, setIntake] = useState(false)   // AS 접수 팝업 (경로 A)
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

  const pub = companies.find((c) => c.id === (conv?.company.id ?? companyId))
  const name = conv?.company.name ?? pub?.name ?? ''
  const category = conv?.company.category ?? pub?.category ?? ''
  const tools = conv?.company.tools ?? pub?.tools ?? []
  const greeting: Message = { id: 0, role: 'assistant', content: pub?.greeting || `안녕하세요, ${name} AI 상담원입니다. 무엇을 도와드릴까요?`, trace: [], sources: [], created_at: '' }
  const messages = [...(conv ? conv.messages : [greeting, ...(user ? [] : guestMsgs)]), ...pending]
  useEffect(() => { bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight, behavior: 'smooth' }) }, [messages.length, busy])
  useEffect(() => {  // 답변 글자가 늘어나면 따라 내려간다 (위로 올려 읽는 중이면 그대로 둔다)
    const el = bodyRef.current
    if (prog.text && el && nearBottom(el)) el.scrollTo({ top: el.scrollHeight })
  }, [prog.text])
  useEffect(() => () => abortRef.current?.abort(), [])   // 화면을 떠나면(로그인·로그아웃 초기화 포함) 받기를 멈춘다
  const newSignal = () => { abortRef.current?.abort(); abortRef.current = new AbortController(); return abortRef.current.signal }
  const aborted = (e: unknown) => (e as Error).name === 'AbortError'

  const clearImage = () => { setImage(null); if (fileRef.current) fileRef.current.value = '' }

  const sendGuest = async (t: string) => {
    if (!companyId) return
    const mine: Message = { id: -Date.now(), role: 'user', content: t, image_url: imageUrl || null, trace: [], sources: [], created_at: nowTs() }
    const fd = new FormData()
    fd.append('text', t)
    if (image) fd.append('image', image)
    fd.append('request_id', prog.start())
    // 이전 대화: 고객 말·답변 내용과, 답변이 추가 정보를 물었는지(trace)만 보낸다. 인사말은 빼고 보낸다.
    fd.append('history', JSON.stringify(guestMsgs.map((m) => ({ role: m.role, content: m.content, ...(m.role === 'assistant' ? { trace: m.trace } : {}) }))))
    setPending([mine])
    setText(''); clearImage(); setBusy(true)
    try {
      const signal = newSignal()
      const reply = await api.stream<Message>(`/api/public/companies/${companyId}/chat`, fd, prog.onEvent, signal)
      await prog.drain(reply.content)   // 글자가 다 보인 뒤에 최종 메시지로 바꾼다
      if (signal.aborted) return
      const next = [...guestMsgs, mine, { ...reply, id: -Date.now() - 1, created_at: nowTs() }]
      setGuestMsgs(next); setPending([])
    } catch (e) {
      if (aborted(e)) return
      toast((e as Error).message, true); setPending([]); setText(t)
    } finally { setBusy(false); prog.stop() }
  }

  const send = async (override?: string) => {
    const t = (override ?? text).trim()
    if (busy || (!t && !image)) return
    if (!user) return sendGuest(t)
    const fd = new FormData()
    fd.append('text', t)
    if (image) fd.append('image', image)
    fd.append('request_id', prog.start())
    setPending([{ id: -Date.now(), role: 'user', content: t, image_url: imageUrl || null, trace: [], sources: [], created_at: nowTs() }])
    setText(''); clearImage(); setBusy(true)
    try {
      let cid = conv?.id
      if (!cid) cid = (await api.post<{ id: number }>('/api/customer/conversations', { company_id: companyId })).id
      const signal = newSignal()
      const reply = await api.stream<Message>(`/api/customer/conversations/${cid}/messages`, fd, prog.onEvent, signal)
      await prog.drain(reply.content)   // 글자가 다 보인 뒤에 저장된 대화로 바꾼다
      if (signal.aborted) return        // 그사이 화면을 떠났으면 이동하지 않는다
      onSent()
      if (conv) { setConv(await api.get<Conv>(`/api/customer/conversations/${cid}`)); setPending([]) }
      else go(`/chat/${cid}`)   // 새 상담은 저장된 대화 주소로 옮긴다 (사이드바 대화 기록에 생김)
    } catch (e) {
      if (aborted(e)) return
      toast((e as Error).message, true); setPending([]); setText(t)
    } finally { setBusy(false); prog.stop() }
  }

  // [AS 접수하기] 카드: 비회원은 로그인 안내, 로그인 고객은 접수 팝업
  const onCard = (c: Card) => {
    if (c.type !== 'as_intake') return
    if (!user || c.login_required) { account.onLogin(); return }
    if (conv) setIntake(true)
  }
  const afterIntake = async () => {
    onSent()
    if (conv) setConv(await api.get<Conv>(`/api/customer/conversations/${conv.id}`))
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
        <MessageList messages={messages} companyName={name} onCard={onCard} />
        {busy && <AnswerWaiting stage={prog.stage} elapsed={prog.elapsed} text={prog.text} companyName={name} />}
      </div>
      {intake && conv && <AsIntakeModal convId={conv.id} onClose={() => setIntake(false)} onDone={afterIntake} />}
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
