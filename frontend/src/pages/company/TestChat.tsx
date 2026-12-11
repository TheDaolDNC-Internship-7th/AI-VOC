import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../../api/client'
import type { Message } from '../../api/types'
import { AnswerWaiting, nearBottom, useAnswerProgress } from '../../components/AnswerProgress'
import PromptBox from '../../components/PromptBox'
import { Icon, Switch, useToast } from '../../components/ui'
import MessageList from '../customer/MessageList'
import { useCompany } from './useCompany'

const DEV_KEY = 'voc.testDev'
const nowTs = () => { const d = new Date(); return `0000-00-00 ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}` }

/**
 * 종합 테스트: 저장된 업체 설정·지식으로 실제 상담 에이전트와 고객처럼 대화해 본다.
 * 대화는 이 화면에만 있고 DB에 저장하지 않는다 (POST /api/company/test-chat, 이전 대화는 매번 함께 보냄).
 * 답변은 고객 화면처럼 스트리밍(?stream=1)으로 받는다.
 * 개발자 모드: 에이전트 판단 이력과 근거 문서(점수)를 함께 보여 준다.
 */
export default function TestChat() {
  const { company } = useCompany()
  const [msgs, setMsgs] = useState<Message[]>([])
  const [text, setText] = useState('')
  const [image, setImage] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const prog = useAnswerProgress()  // 답변 대기 단계 표시와 받는 중인 답변 글자
  const abortRef = useRef<AbortController | null>(null)
  const [dev, setDev] = useState(() => localStorage.getItem(DEV_KEY) === 'on')
  const bodyRef = useRef<HTMLDivElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const seq = useRef(1)
  const toast = useToast()
  const imageUrl = useMemo(() => (image ? URL.createObjectURL(image) : ''), [image])

  useEffect(() => { bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight, behavior: 'smooth' }) }, [msgs.length, busy, dev])
  useEffect(() => {  // 답변 글자가 늘어나면 따라 내려간다 (위로 올려 읽는 중이면 그대로 둔다)
    const el = bodyRef.current
    if (prog.text && el && nearBottom(el)) el.scrollTo({ top: el.scrollHeight })
  }, [prog.text])
  useEffect(() => () => abortRef.current?.abort(), [])   // 다른 탭으로 옮기면 받기를 멈춘다
  if (!company) return <div className="state-card"><span className="spinner" />불러오는 중…</div>

  const toggleDev = (v: boolean) => { setDev(v); localStorage.setItem(DEV_KEY, v ? 'on' : 'off') }
  const clearImage = () => { setImage(null); if (fileRef.current) fileRef.current.value = '' }
  const reset = () => { setMsgs([]); setText(''); clearImage() }

  const send = async () => {
    const t = text.trim()
    if (busy || (!t && !image)) return
    const history = msgs.map((m) => ({ role: m.role, content: m.content, trace: m.trace }))
    const fd = new FormData()
    fd.append('text', t)
    fd.append('history', JSON.stringify(history))
    if (image) fd.append('image', image)
    fd.append('request_id', prog.start())
    setMsgs((l) => [...l, { id: seq.current++, role: 'user', content: t, image_url: imageUrl || null, trace: [], sources: [], created_at: nowTs() }])
    setText(''); setImage(null); if (fileRef.current) fileRef.current.value = ''
    setBusy(true)
    try {
      abortRef.current?.abort(); abortRef.current = new AbortController()
      const signal = abortRef.current.signal
      const r = await api.stream<Pick<Message, 'content' | 'trace' | 'sources' | 'latency_ms'>>('/api/company/test-chat', fd, prog.onEvent, signal)
      await prog.drain(r.content)   // 글자가 다 보인 뒤에 최종 메시지로 바꾼다
      if (signal.aborted) return
      setMsgs((l) => [...l, { id: seq.current++, role: 'assistant', ...r, created_at: nowTs() }])
    } catch (e) {
      if ((e as Error).name === 'AbortError') return
      toast((e as Error).message, true)
      setMsgs((l) => l.slice(0, -1)); setText(t)   // 고객 화면처럼 보낸 말을 입력창으로 되돌린다
    } finally { setBusy(false); prog.stop() }
  }

  const greeting: Message = { id: 0, role: 'assistant', content: company.greeting || `안녕하세요, ${company.name} AI 상담원입니다. 무엇을 도와드릴까요?`, trace: [], sources: [], created_at: '' }
  const canImage = company.tools.includes('analyze_image')
  return (
    <>
      <div className="page-title">종합 테스트
        <div className="test-tools">
          <label>개발자 모드<Switch checked={dev} onChange={toggleDev} label="개발자 모드" /></label>
          <button className="btn ghost sm" onClick={reset} disabled={busy || !msgs.length}>대화 초기화</button>
        </div>
      </div>
      <div className="page-desc">저장된 업체 설정과 지식으로 고객 화면과 같은 상담을 해 봅니다. 대화는 저장되지 않습니다.{dev && ' 개발자 모드에서는 에이전트의 판단 이력과 근거 문서가 함께 보입니다.'}</div>

      <section className="card test-chat">
        <div className="conv-body" ref={bodyRef}>
          <MessageList messages={[greeting, ...msgs]} companyName={company.name} dev={dev} />
          {busy && <AnswerWaiting stage={prog.stage} elapsed={prog.elapsed} text={prog.text} companyName={company.name} />}
        </div>
        <div className="conv-input">
          {image && <div className="att-chip"><img src={imageUrl} alt="" /><span className="ellipsis">{image.name}</span><button className="icon-btn xs" aria-label="첨부 빼기" onClick={clearImage}><Icon name="x" size={14} /></button></div>}
          <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => setImage(e.target.files?.[0] ?? null)} />
          <PromptBox value={text} onChange={setText} onSubmit={send} disabled={busy} canSubmit={!!text.trim() || !!image} autoFocus
            placeholder="고객처럼 문의해 보세요"
            left={<button className="icon-btn" title={canImage ? '사진 첨부' : '사진 첨부 (이미지 인식이 꺼져 있음)'} aria-label="사진 첨부" onClick={() => fileRef.current?.click()}><Icon name="paperclip" size={18} /></button>} />
        </div>
      </section>
    </>
  )
}
