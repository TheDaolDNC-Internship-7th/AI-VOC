import { useEffect, useRef, useState } from 'react'
import type { User } from '../api/types'
import { go } from '../lib/router'
import { manageHome } from '../pages/manage/ManageShell'
import { Icon } from './ui'

export interface Account { user: User | null; onLogin: () => void; onLogout: () => void }

const ROLE_TITLE: Record<string, string> = { customer: '고객', company: '업체 관리자', admin: '시스템 관리자' }

export function UserAvatar({ user, size = 36 }: { user: User; size?: number }) {
  return <span className={`user-avatar r-${user.role}`} style={{ width: size, height: size, fontSize: size * 0.42 }} aria-hidden="true">{user.name[0]}</span>
}

// 오른쪽 위 계정 영역. 비로그인: [로그인] 버튼. 로그인: 아바타 → 역할별 관리 화면 바로가기·로그아웃 드롭다운.
export default function AccountMenu({ account, inManage = false }: { account: Account; inManage?: boolean }) {
  const { user, onLogin, onLogout } = account
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    addEventListener('mousedown', close); addEventListener('keydown', esc)
    return () => { removeEventListener('mousedown', close); removeEventListener('keydown', esc) }
  }, [open])

  if (!user) return <button className="btn primary pill" onClick={onLogin}><Icon name="login" size={16} />로그인</button>

  const home = manageHome(user)
  const move = (path: string) => { setOpen(false); go(path) }
  return (
    <div className="account-wrap">
    {!inManage && home && <button className="btn ghost sm" onClick={() => go(home.path)}><Icon name={user.role === 'admin' ? 'shield' : 'sliders'} size={15} />{home.label}</button>}
    <div className="account" ref={ref}>
      <button className="account-btn" aria-label={`${user.name} 계정 메뉴`} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        <UserAvatar user={user} size={34} />
        <Icon name="chevronDown" size={14} />
      </button>
      {open && (
        <div className="menu" role="menu">
          <div className="menu-head">
            <UserAvatar user={user} size={40} />
            <div>
              <div className="who">{user.name}</div>
              <div className="small muted">{user.company_name ?? user.email}</div>
            </div>
            <span className={`role-tag r-${user.role}`}>{ROLE_TITLE[user.role] ?? user.role}</span>
          </div>
          {(inManage || home) && <div className="menu-sep" />}
          {inManage && <button role="menuitem" className="menu-item" onClick={() => move('/')}><Icon name="message" />상담 화면으로</button>}
          {!inManage && home && <button role="menuitem" className="menu-item strong" onClick={() => move(home.path)}><Icon name={user.role === 'admin' ? 'shield' : 'sliders'} />{home.label}</button>}
          <div className="menu-sep" />
          <button role="menuitem" className="menu-item" onClick={() => { setOpen(false); onLogout() }}><Icon name="logout" />로그아웃</button>
        </div>
      )}
    </div>
    </div>
  )
}
