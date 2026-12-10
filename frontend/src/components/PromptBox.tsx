import type { ReactNode } from 'react'
import { Icon } from './ui'

// 채팅 입력창(컴포저). Enter 전송, Shift+Enter 줄바꿈 (한글 조합 중 Enter 는 무시).
export default function PromptBox({ value, onChange, onSubmit, placeholder, disabled, canSubmit, left, autoFocus, size = 'md', footer }: {
  value: string; onChange: (v: string) => void; onSubmit: () => void; placeholder?: string
  disabled?: boolean; canSubmit?: boolean; left?: ReactNode; autoFocus?: boolean; size?: 'md' | 'lg'; footer?: ReactNode
}) {
  const ready = (canSubmit ?? !!value.trim()) && !disabled
  return (
    <div className={`prompt ${size}`}>
      <textarea rows={1} value={value} placeholder={placeholder} autoFocus={autoFocus} aria-label="메시지 입력"
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); if (ready) onSubmit() } }} />
      <div className="prompt-bar">
        {left}
        <span className="prompt-foot">{footer ?? <><kbd>Enter</kbd> 보내기 · <kbd>Shift</kbd>+<kbd>Enter</kbd> 줄바꿈</>}</span>
        <button className="send" disabled={!ready} aria-label="보내기" title="보내기" onClick={onSubmit}><Icon name="arrowUp" size={18} stroke={2.4} /></button>
      </div>
    </div>
  )
}
