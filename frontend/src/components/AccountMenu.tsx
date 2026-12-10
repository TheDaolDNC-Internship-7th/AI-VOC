import { useEffect, useRef, useState } from 'react'
import type { User } from '../api/types'
import { go } from '../lib/router'
import { manageHome } from '../pages/manage/ManageShell'

export interface Account { user: User | null; onLogin: () => void; onLogout: () => void }

const ROLE_TITLE: Record<string, string> = { customer: '고객', company: '업체 관리자', admin: '시스템 관리자' }

// 오른쪽 위 계정 영역. 비로그인: [로그인] 버튼. 로그인: 이름 첫 글자 동그라미 → 역할별 관리 화면 바로가기·로그아웃.
export default function AccountMenu({ account, inManage = false }: { account: Account; inManage?: boolean }) {
  const { user, onLogin, onLogout } = account
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false) }
    addEventListener('mousedown', close)
    return () => removeEventListener('mousedown', close)
  }, [open])

  if (!user) return <button className="btn-login" onClick={onLogin}>로그인</button>

  const home = manageHome(user)
  const move = (path: string) => { setOpen(false); go(path) }
  return (
    <div className="account" ref={ref}>
      <button className="account-avatar" aria-label="계정 메뉴" aria-expanded={open} onClick={() => setOpen(!open)}>{user.name[0]}</button>
      {open && (
        <div className="account-pop" role="menu">
          <div className="small muted">{ROLE_TITLE[user.role] ?? user.role}</div>
          <div className="who"><b>{user.name}</b>{user.company_name && <span className="muted"> · {user.company_name}</span>}</div>
          {inManage
            ? <button className="btn-outline" onClick={() => move('/')}>상담 화면(대문)으로</button>
            : home && <button className="btn-outline" onClick={() => move(home.path)}>{home.label}</button>}
          <button className="logout" onClick={() => { setOpen(false); onLogout() }}>로그아웃 <span aria-hidden="true">⇨</span></button>
        </div>
      )}
    </div>
  )
}
