import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Role, User } from '../api/types'
import { Modal, useToast } from './ui'

const ROLES: { role: Role; title: string }[] = [
  { role: 'customer', title: '고객' },
  { role: 'company', title: '업체 관리자' },
  { role: 'admin', title: '시스템 관리자' },
]

// 프로토타입 로그인: 비밀번호 없이 데모 계정을 고른다 (본 개발에서 이메일·비밀번호로 교체).
export default function LoginModal({ onLogin, onClose }: { onLogin: (u: User) => void; onClose: () => void }) {
  const [users, setUsers] = useState<User[]>([])
  const [role, setRole] = useState<Role>('customer')
  const toast = useToast()
  useEffect(() => { api.get<User[]>('/api/auth/demo-users').then(setUsers).catch((e) => toast(e.message, true)) }, [toast])

  const login = async (id: number) => {
    try { onLogin(await api.post<User>('/api/auth/login', { user_id: id })) } catch (e) { toast((e as Error).message, true) }
  }
  const list = users.filter((u) => u.role === role)

  return (
    <Modal title="로그인" onClose={onClose} width={480}>
      <div className="role-pick" role="tablist" aria-label="계정 유형">
        {ROLES.map((r) => (
          <button key={r.role} role="tab" aria-selected={role === r.role} className={role === r.role ? 'on' : ''} onClick={() => setRole(r.role)}>
            {r.title}
          </button>
        ))}
      </div>
      <div className="acct-list">
        {list.map((u) => (
          <button key={u.id} className="acct" onClick={() => login(u.id)} disabled={u.status !== 'active'}>
            <span className="acct-text"><b>{u.name}</b><span className="small muted">{u.company_name ?? u.email}{u.status !== 'active' ? ' · 정지됨' : ''}</span></span>
          </button>
        ))}
        {!list.length && <div className="empty">데모 계정을 불러오는 중…</div>}
      </div>
      <p className="small muted mt-16">프로토타입은 비밀번호 없이 데모 계정으로 로그인합니다.</p>
    </Modal>
  )
}
