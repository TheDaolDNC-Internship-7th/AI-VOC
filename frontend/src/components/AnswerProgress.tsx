import { useCallback, useEffect, useRef, useState } from 'react'
import { api, type StreamEvent } from '../api/client'
import Markdown from './Markdown'

// 답변 대기 단계 표시: "질문을 이해하는 중 → 매뉴얼을 찾는 중 → 답변을 작성하는 중" + 경과 시간.
// 보낼 때 start()로 요청 id 를 만들어 메시지와 함께 보낸다(request_id).
// - 스트리밍(?stream=1, 기본): 단계는 응답 스트림의 {"stage"} 줄로 받는다 → onEvent 에 넘기면 된다.
// - 스트리밍이 아닐 때(start({ poll: true })): 답을 기다리는 동안 1초마다 서버의 현재 단계를 읽는다.
// 로컬 LLM(CPU)은 답변에 수십 초가 걸릴 수 있어서, 무엇을 하는 중인지와 얼마나 지났는지를 보여 준다.

const newId = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`  // http 접속에서도 동작 (crypto.randomUUID 는 https 전용)

// 글자 표시 속도: 서버(특히 RunPod 프록시)가 글자를 한꺼번에 보내도 사람이 따라 읽을 수 있게 화면에서 조금씩 풀어 보인다.
// 40ms마다 2~4자 → 초당 50자(기본) ~ 100자(밀린 글자가 많을 때). 밀린 글자 60자마다 한 칸씩 빨라진다.
const TICK_MS = 40
const MIN_STEP = 2
const MAX_STEP = 4
const CATCHUP_PER = 60
const reducedMotion = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches

export function useAnswerProgress() {
  const [stage, setStage] = useState<string | null>(null)
  const [elapsed, setElapsed] = useState(0)
  const [text, setText] = useState('')       // 화면에 보이는 답변 글자 (받은 글자를 조금씩 풀어 놓은 것)
  const timer = useRef<number | null>(null)
  const active = useRef<string | null>(null)
  const buf = useRef('')                     // 지금까지 받은 답변 글자
  const shown = useRef(0)                    // 그중 화면에 보인 글자 수
  const ticker = useRef<number | null>(null)
  const drained = useRef<(() => void)[]>([])  // 표시가 끝나길 기다리는 쪽

  const settle = () => { const w = drained.current; drained.current = []; w.forEach((f) => f()) }

  const stopTicker = () => { if (ticker.current) clearInterval(ticker.current); ticker.current = null }

  const tick = useCallback(() => {
    const all = buf.current
    if (shown.current >= all.length) { stopTicker(); settle(); return }
    const step = Math.min(MAX_STEP, Math.max(MIN_STEP, Math.ceil((all.length - shown.current) / CATCHUP_PER)))
    let n = Math.min(all.length, shown.current + step)
    const c = all.charCodeAt(n - 1)
    if (c >= 0xd800 && c <= 0xdbff) n++     // 이모지 등 두 칸짜리 글자를 반으로 자르지 않는다
    shown.current = n
    setText(all.slice(0, n))
  }, [])

  const reveal = useCallback(() => {
    if (reducedMotion()) {                   // 움직임 줄이기 설정이면 받은 대로 바로 보인다
      shown.current = buf.current.length; setText(buf.current); settle(); return
    }
    if (ticker.current == null) ticker.current = window.setInterval(tick, TICK_MS)
  }, [tick])

  const clearText = useCallback(() => {
    buf.current = ''; shown.current = 0
    stopTicker()
    setText('')
  }, [])

  const stop = useCallback(() => {
    if (timer.current) clearInterval(timer.current)
    timer.current = null; active.current = null
    setStage(null); setElapsed(0); clearText(); settle()
  }, [clearText])

  /** 답변을 다 받은 뒤 호출: 화면 표시가 끝까지 따라잡으면 끝난다. 그 뒤에 최종 메시지로 바꾸면 글자가 튀지 않는다.
   *  final: 최종 답변. 글자 조각 없이 한 번에 온 답(되묻기·안내 문구 등)도 같은 속도로 풀어 보인다. */
  const drain = useCallback((final?: string) => new Promise<void>((resolve) => {
    if (!buf.current && final) buf.current = final
    if (shown.current >= buf.current.length) { resolve(); return }
    drained.current.push(resolve)
    reveal()
  }), [reveal])

  const start = useCallback(({ poll = false }: { poll?: boolean } = {}) => {
    stop()
    const id = newId(), t0 = Date.now()
    active.current = id
    timer.current = window.setInterval(() => {
      setElapsed(Math.floor((Date.now() - t0) / 1000))
      if (!poll) return
      api.get<{ stage: string | null }>(`/api/public/progress/${id}`)
        .then((r) => { if (r.stage && active.current === id) setStage(r.stage) })  // 끝난 뒤 늦게 온 응답은 무시
        .catch(() => { /* 단계 표시는 보조 정보 — 실패해도 대기 표시는 유지 */ })
    }, 1000)
    return id
  }, [stop])

  /** 스트림 한 줄 반영. 받은 글자는 쌓아 두고, 화면에는 정해진 속도로 풀어 보인다. */
  const onEvent = useCallback((ev: StreamEvent) => {
    if (ev.stage) setStage(ev.stage)
    if (ev.reset) clearText()
    if (ev.delta) { buf.current += ev.delta; reveal() }
  }, [clearText, reveal])

  useEffect(() => () => {
    if (timer.current) clearInterval(timer.current)
    stopTicker(); settle()
  }, [])
  return { stage, elapsed, text, start, stop, onEvent, drain }
}

/** 답을 기다리는 동안: 글자가 오기 전에는 단계·경과 시간, 오기 시작하면 작성 중인 답변 말풍선. */
export function AnswerWaiting({ stage, elapsed, text = '', companyName }: { stage: string | null; elapsed: number; text?: string; companyName?: string }) {
  if (text) {
    return (
      <div className="msg">
        {companyName && <span className="avatar">{companyName[0]}</span>}
        <div className="msg-col">
          <div className="bubble streaming" aria-busy="true">
            <Markdown text={text} />
          </div>
        </div>
        <span className="sr-only" role="status">답변을 작성하는 중</span>
      </div>
    )
  }
  return (
    <div className="msg">
      <div className="bubble answer-wait">
        <span className="typing-dots" aria-hidden="true"><i /><i /><i /></span>
        <span role="status" aria-live="polite">{stage ?? '답변을 준비하는 중'}</span>
        {elapsed >= 3 && <span className="wait-time" aria-hidden="true">{elapsed}초</span>}
        {elapsed >= 20 && <span className="wait-hint">AI가 이 PC에서 직접 답을 만들고 있어 1분 정도 걸릴 수 있어요.</span>}
      </div>
    </div>
  )
}

/** 대화 영역이 맨 아래 근처에 있는지 (사용자가 위로 올려 읽는 중이면 자동 스크롤하지 않는다) */
export function nearBottom(el: HTMLElement | null, gap = 120) {
  return !el || el.scrollHeight - el.scrollTop - el.clientHeight < gap
}
