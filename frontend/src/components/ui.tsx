import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'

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

// 선 아이콘 세트 (24×24, stroke). 이모지는 글꼴마다 크기가 달라 화면 아이콘은 모두 SVG 로 그린다. 색은 부모 글자색을 따른다.
const ICON_PATHS = {
  edit: 'M12 20h9 M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z',
  trash: 'M3 6h18 M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2 M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6 M10 11v6 M14 11v6',
  search: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14Z M21 21l-4.3-4.3',
  plus: 'M12 5v14 M5 12h14',
  panel: 'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z M9 4v16',
  arrowUp: 'M12 19V5 M5 12l7-7 7 7',
  arrowRight: 'M5 12h14 M12 5l7 7-7 7',
  paperclip: 'm21 12-8.5 8.5a5 5 0 0 1-7-7L14 5a3.3 3.3 0 0 1 4.7 4.7l-8.5 8.5a1.7 1.7 0 0 1-2.4-2.4L15.5 8',
  chevronDown: 'm6 9 6 6 6-6',
  chevronRight: 'm9 6 6 6-6 6',
  message: 'M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z',
  history: 'M3 12a9 9 0 1 0 3-6.7L3 8 M3 3v5h5 M12 7v5l3 2',
  sparkles: 'M12 3l1.8 4.7 4.7 1.8-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8Z M19 15l.8 2.2 2.2.8-2.2.8L19 21l-.8-2.2-2.2-.8 2.2-.8Z',
  sliders: 'M4 6h9 M17 6h3 M4 12h3 M11 12h9 M4 18h11 M19 18h1 M15 4v4 M9 10v4 M17 16v4',
  book: 'M4 19.5V5a2 2 0 0 1 2-2h14v14H6a2 2 0 0 0-2 2.5Z M4 19.5A2 2 0 0 0 6 21h14v-4 M8 7h8 M8 11h5',
  plug: 'M9 2v6 M15 2v6 M6 8h12v3a6 6 0 0 1-12 0Z M12 17v5',
  chart: 'M3 3v18h18 M7 15l4-4 3 3 5-6',
  list: 'M8 6h13 M8 12h13 M8 18h13 M3.5 6h.01 M3.5 12h.01 M3.5 18h.01',
  users: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z M22 21v-2a4 4 0 0 0-3-3.9 M16 3.1a4 4 0 0 1 0 7.8',
  logout: 'M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4 M16 17l5-5-5-5 M21 12H9',
  login: 'M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4 M10 17l5-5-5-5 M15 12H3',
  home: 'M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1Z',
  image: 'M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z M8.5 10a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3Z M21 15l-5-5L5 21',
  globe: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z M3 12h18 M12 3a14 14 0 0 1 0 18 M12 3a14 14 0 0 0 0 18',
  listChecks: 'M3 6l2 2 3-3 M3 13l2 2 3-3 M11 7h10 M11 14h10 M11 20h10',
  check: 'M20 6 9 17l-5-5',
  x: 'M18 6 6 18 M6 6l12 12',
  clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z M12 7v5l3 2',
  phone: 'M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.7a2 2 0 0 1-.5 2.1L8 9.8a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.7.7a2 2 0 0 1 1.7 2Z',
  store: 'M3 9l1.5-5h15L21 9 M4 9v11h16V9 M3 9a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0 M10 20v-5h4v5',
  washer: 'M5 2h14a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1Z M4 7h16 M12 18a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z M8 4.5h.01 M11 4.5h.01',
  tooth: 'M7 3C4.5 3 3 5 3 7.5c0 2 1 3.5 1.5 5.5.6 2.4.8 8 2.8 8 1.7 0 1.6-5 3.2-5h3c1.6 0 1.5 5 3.2 5 2 0 2.2-5.6 2.8-8 .5-2 1.5-3.5 1.5-5.5C21 5 19.5 3 17 3c-2 0-3 1-5 1S9 3 7 3Z',
  wifi: 'M5 12.5a10 10 0 0 1 14 0 M8.5 16a5 5 0 0 1 7 0 M2 9a15 15 0 0 1 20 0 M12 19.5h.01',
  shirt: 'M20.4 6.6 16 4a4 4 0 0 1-8 0L3.6 6.6a1 1 0 0 0-.5 1.2l1.4 3.6a1 1 0 0 0 1.2.6L8 11v9a1 1 0 0 0 1 1h6a1 1 0 0 0 1-1v-9l2.3 1a1 1 0 0 0 1.2-.6l1.4-3.6a1 1 0 0 0-.5-1.2Z',
  heart: 'M19 14c1.5-1.5 3-3.2 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.8 0-3 .5-4.5 2-1.5-1.5-2.7-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4 3 5.5l7 7Z',
  shield: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z',
  upload: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4 M17 8l-5-5-5 5 M12 3v12',
  code: 'm16 18 6-6-6-6 M8 6l-6 6 6 6',
  bot: 'M12 8V4H8 M6 8h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2Z M2 14h2 M20 14h2 M15 13v2 M9 13v2',
  info: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z M12 16v-4 M12 8h.01',
  key: 'M15.5 7.5 19 4 M21 2l-2 2 M15 9.5 17.5 12 M14.5 9a4.5 4.5 0 1 1-6.4 6.4A4.5 4.5 0 0 1 14.5 9Z',
} as const
export type IconName = keyof typeof ICON_PATHS

export function Icon({ name, size = 16, stroke = 2 }: { name: IconName; size?: number; stroke?: number }) {
  return (
    <svg className="ico" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={stroke}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICON_PATHS[name]} /></svg>
  )
}

/** 표준 토글 스위치 (role="switch"). */
export function Switch({ checked, onChange, disabled, label }: { checked: boolean; onChange: (v: boolean) => void; disabled?: boolean; label: string }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled}
      className={`switch ${checked ? 'on' : ''}`} onClick={() => onChange(!checked)}><span /></button>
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
      <button disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label="이전 페이지">‹</button>
      {pages.map((p) => <button key={p} className={p === page ? 'on' : ''} onClick={() => onChange(p)}>{p}</button>)}
      <button disabled={page >= last} onClick={() => onChange(page + 1)} aria-label="다음 페이지">›</button>
    </div>
  )
}

export function Modal({ title, onClose, children, width }: { title: ReactNode; onClose: () => void; children: ReactNode; width?: number }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="modal-bg" onClick={onClose}>
      <div className="modal" style={width ? { width } : undefined} onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true">
        <div className="mh">{title}<span className="spacer" /><button className="icon-btn" aria-label="닫기" onClick={onClose}><Icon name="x" size={18} /></button></div>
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
  const [t, setT] = useState<{ msg: string; err: boolean; id: number } | null>(null)
  const show = useCallback((msg: string, err = false) => {
    const id = Date.now()
    setT({ msg, err, id })
    setTimeout(() => setT((cur) => (cur?.id === id ? null : cur)), 2800)
  }, [])
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {t && <div key={t.id} className={`toast ${t.err ? 'err' : ''}`} role="status"><Icon name={t.err ? 'info' : 'check'} size={16} />{t.msg}</div>}
    </ToastCtx.Provider>
  )
}
