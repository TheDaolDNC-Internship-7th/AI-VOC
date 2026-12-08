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
