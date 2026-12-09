import { createContext, useCallback, useContext, useState, type ReactNode } from 'react'

export function Tabs<T extends string>({ items, value, onChange }: { items: [T, string][]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="tabs" role="tablist">
      {items.map(([k, label]) => (
        <button key={k} role="tab" aria-selected={value === k} className={value === k ? 'on' : ''} onClick={() => onChange(k)}>{label}</button>
      ))}
    </div>
  )
}

export function Seg<T extends string | number>({ items, value, onChange }: { items: [T, string][]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="seg">
      {items.map(([k, label]) => (
        <button key={String(k)} className={value === k ? 'on' : ''} onClick={() => onChange(k)}>{label}</button>
      ))}
    </div>
  )
}

// 선 아이콘 (이모지는 글꼴마다 크기가 달라 버튼 아이콘에는 SVG 를 쓴다). 색은 부모 글자색을 따른다.
const ICON_PATHS = {
  edit: 'M12 20h9 M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z',
  trash: 'M3 6h18 M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2 M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6 M10 11v6 M14 11v6',
}
export function Icon({ name, size = 16 }: { name: keyof typeof ICON_PATHS; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICON_PATHS[name]} /></svg>
  )
}

export function Badge({ tone, children }: { tone?: string; children: ReactNode }) {
  return <span className={`badge ${tone ?? ''}`}>{children}</span>
}

export function Pager({ page, total, size, onChange }: { page: number; total: number; size: number; onChange: (p: number) => void }) {
  const last = Math.max(1, Math.ceil(total / size))
  const start = Math.max(1, Math.min(page - 4, last - 9))
  const pages = Array.from({ length: Math.min(10, last) }, (_, i) => start + i)
  return (
    <div className="pager">
      <button disabled={page <= 1} onClick={() => onChange(page - 1)}>‹</button>
      {pages.map((p) => <button key={p} className={p === page ? 'on' : ''} onClick={() => onChange(p)}>{p}</button>)}
      <button disabled={page >= last} onClick={() => onChange(page + 1)}>›</button>
    </div>
  )
}

export function Modal({ title, onClose, children }: { title: ReactNode; onClose: () => void; children: ReactNode }) {
  return (
    <div className="modal-bg" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()} role="dialog">
        <div className="mh">{title}<span className="spacer" /><button className="btn sm" onClick={onClose}>닫기</button></div>
        <div className="mb">{children}</div>
      </div>
    </div>
  )
}

export function PageHead({ crumb, title, desc, right }: { crumb: string; title: string; desc?: string; right?: ReactNode }) {
  return (
    <>
      <div className="crumb">홈 › {crumb}</div>
      <div className="page-title">{title}<span className="spacer" />{right}</div>
      {desc && <p className="page-desc">{desc}</p>}
    </>
  )
}

const ToastCtx = createContext<(msg: string, err?: boolean) => void>(() => {})
export const useToast = () => useContext(ToastCtx)
export function ToastProvider({ children }: { children: ReactNode }) {
  const [t, setT] = useState<{ msg: string; err: boolean } | null>(null)
  const show = useCallback((msg: string, err = false) => {
    setT({ msg, err })
    setTimeout(() => setT(null), 2600)
  }, [])
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {t && <div className={`toast ${t.err ? 'err' : ''}`} role="status">{t.msg}</div>}
    </ToastCtx.Provider>
  )
}
