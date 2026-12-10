import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Role, User } from '../api/types'
import { Icon, Modal, useToast, type IconName } from './ui'

const ROLES: { role: Role; title: string; desc: string; icon: IconName }[] = [
  { role: 'customer', title: '고객', desc: '상담 내용이 저장되고 대화 기록에서 다시 볼 수 있어요.', icon: 'message' },
  { role: 'company', title: '업체 관리자', desc: '업체 설정, 지식 등록, API 등록 화면을 씁니다.', icon: 'store' },
  { role: 'admin', title: '시스템 관리자', desc: '모델 사용 현황, 로그, 업체·사용자를 관리합니다.', icon: 'shield' },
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
    <Modal title={<span className="row"><span className="brand-mark sm"><Icon name="sparkles" size={14} /></span>AI VOC 로그인</span>} onClose={onClose} width={560}>
      <div className="role-pick" role="tablist" aria-label="계정 유형">
        {ROLES.map((r) => (
          <button key={r.role} role="tab" aria-selected={role === r.role} className={role === r.role ? 'on' : ''} onClick={() => setRole(r.role)}>
            <Icon name={r.icon} size={18} /><b>{r.title}</b>
          </button>
        ))}
      </div>
      <p className="small muted role-desc">{ROLES.find((r) => r.role === role)?.desc}</p>
      <div className="acct-list">
        {list.map((u) => (
          <button key={u.id} className="acct" onClick={() => login(u.id)} disabled={u.status !== 'active'}>
            <span className={`user-avatar r-${u.role}`} style={{ width: 36, height: 36 }}>{u.name[0]}</span>
            <span className="acct-text"><b>{u.name}</b><span className="small muted">{u.company_name ?? u.email}{u.status !== 'active' ? ' · 정지됨' : ''}</span></span>
            <Icon name="arrowRight" size={16} />
          </button>
        ))}
        {!list.length && <div className="empty">데모 계정을 불러오는 중…</div>}
      </div>
      <p className="small muted mt-16 row"><Icon name="info" size={14} />프로토타입은 비밀번호 없이 데모 계정으로 로그인합니다.</p>
    </Modal>
  )
}
