import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api/client'

// 답변 대기 단계 표시: "질문을 이해하는 중 → 매뉴얼을 찾는 중 → 답변을 작성하는 중" + 경과 시간.
// 보낼 때 start()로 요청 id 를 만들어 메시지와 함께 보내고(request_id), 답을 기다리는 동안 1초마다 서버의 현재 단계를 읽는다.
// 로컬 LLM(CPU)은 답변에 수십 초가 걸릴 수 있어서, 무엇을 하는 중인지와 얼마나 지났는지를 보여 준다.

const newId = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`  // http 접속에서도 동작 (crypto.randomUUID 는 https 전용)

export function useAnswerProgress() {
  const [stage, setStage] = useState<string | null>(null)
  const [elapsed, setElapsed] = useState(0)
  const timer = useRef<number | null>(null)
  const active = useRef<string | null>(null)

  const stop = useCallback(() => {
    if (timer.current) clearInterval(timer.current)
    timer.current = null; active.current = null
    setStage(null); setElapsed(0)
  }, [])

  const start = useCallback(() => {
    stop()
    const id = newId(), t0 = Date.now()
    active.current = id
    timer.current = window.setInterval(() => {
      setElapsed(Math.floor((Date.now() - t0) / 1000))
      api.get<{ stage: string | null }>(`/api/public/progress/${id}`)
        .then((r) => { if (r.stage && active.current === id) setStage(r.stage) })  // 끝난 뒤 늦게 온 응답은 무시
        .catch(() => { /* 단계 표시는 보조 정보 — 실패해도 대기 표시는 유지 */ })
    }, 1000)
    return id
  }, [stop])

  useEffect(() => stop, [stop])
  return { stage, elapsed, start, stop }
}

export function AnswerWaiting({ stage, elapsed }: { stage: string | null; elapsed: number }) {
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
