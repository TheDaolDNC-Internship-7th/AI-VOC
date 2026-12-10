import type { ReactNode } from 'react'

// 와이어프레임의 둥근 입력창 + 원형 화살표 보내기 버튼. Enter 전송, Shift+Enter 줄바꿈 (한글 조합 중 Enter 무시).
export default function PromptBox({ value, onChange, onSubmit, placeholder, disabled, canSubmit, left, autoFocus }: {
  value: string; onChange: (v: string) => void; onSubmit: () => void; placeholder?: string
  disabled?: boolean; canSubmit?: boolean; left?: ReactNode; autoFocus?: boolean
}) {
  const ready = (canSubmit ?? !!value.trim()) && !disabled
  return (
    <div className="prompt">
      {left}
      <textarea rows={1} value={value} placeholder={placeholder} autoFocus={autoFocus} aria-label="메시지 입력"
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); if (ready) onSubmit() } }} />
      <button className="send" disabled={!ready} aria-label="보내기" onClick={onSubmit}>
        <svg width="34" height="34" viewBox="0 0 34 34" fill="none" aria-hidden="true">
          <circle cx="17" cy="17" r="15.5" stroke="currentColor" strokeWidth="2" />
          <path d="M17 25V10m0 0-6 6m6-6 6 6" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
    </div>
  )
}
