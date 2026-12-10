import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Role, User } from '../api/types'
import { Modal, useToast } from './ui'

const ROLES: { role: Role; title: string; desc: string }[] = [
  { role: 'customer', title: '일반 사용자 (고객)', desc: '상담 내용이 저장되고 왼쪽 대화 기록에서 다시 볼 수 있습니다.' },
  { role: 'company', title: '업체 관리자', desc: '오른쪽 위 메뉴에서 업체 설정·지식 등록·API 등록 화면으로 들어갑니다.' },
  { role: 'admin', title: '시스템 관리자', desc: '오른쪽 위 메뉴에서 모델 사용 현황·로그·CRM 화면으로 들어갑니다.' },
]

// 프로토타입 로그인: 비밀번호 없이 데모 계정을 고른다 (본 개발에서 이메일·비밀번호로 교체).
export default function LoginModal({ onLogin, onClose, reason }: { onLogin: (u: User) => void; onClose: () => void; reason?: string }) {
  const [users, setUsers] = useState<User[]>([])
  const toast = useToast()
  useEffect(() => { api.get<User[]>('/api/auth/demo-users').then(setUsers).catch((e) => toast(e.message, true)) }, [toast])

  const login = async (id: number) => {
    try { onLogin(await api.post<User>('/api/auth/login', { user_id: id })) } catch (e) { toast((e as Error).message, true) }
  }

  return (
    <Modal title="로그인" onClose={onClose}>
      {reason && <div className="notice">{reason}</div>}
      <div className="login-roles">
        {ROLES.map((r) => (
          <div className="login-role" key={r.role}>
            <h3>{r.title}</h3>
            <div className="small muted">{r.desc}</div>
            {users.filter((u) => u.role === r.role).map((u) => (
              <button key={u.id} className="acct" onClick={() => login(u.id)} disabled={u.status !== 'active'}>
                <span className="avatar">{u.name[0]}</span>
                <span><b>{u.name}</b><br /><span className="small muted">{u.company_name ?? u.email}{u.status !== 'active' ? ' · 정지됨' : ''}</span></span>
              </button>
            ))}
          </div>
        ))}
      </div>
      <p className="small muted mt-16">※ 프로토타입은 비밀번호 없이 데모 계정으로 로그인합니다.</p>
    </Modal>
  )
}
