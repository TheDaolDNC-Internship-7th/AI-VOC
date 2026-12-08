import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Role, User } from '../api/types'
import { useToast } from '../components/ui'

const ROLES: { role: Role; title: string; desc: string }[] = [
  { role: 'admin', title: '시스템 관리자', desc: '모델 사용 현황 대시보드, 오류·감사 로그, 업체·사용자 CRM' },
  { role: 'company', title: '업체', desc: '업체 정보, 매뉴얼(지식) 등록, 인사 메시지·상담 방식·사용 도구 설정' },
  { role: 'customer', title: '일반 사용자 (고객)', desc: '상담할 업체를 골라 그 업체 설정대로 동작하는 AI 상담 채팅' },
]

export default function Login({ onLogin }: { onLogin: (u: User) => void }) {
  const [users, setUsers] = useState<User[]>([])
  const toast = useToast()
  useEffect(() => { api.get<User[]>('/api/auth/demo-users').then(setUsers).catch((e) => toast(e.message, true)) }, [toast])

  const login = async (id: number) => {
    try { onLogin(await api.post<User>('/api/auth/login', { user_id: id })) } catch (e) { toast((e as Error).message, true) }
  }

  return (
    <>
      <div className="login-hero">
        <h1>AI VOC 상담 플랫폼</h1>
        <p>여러 업체가 등록하고, 업체마다 설정한 매뉴얼·말투·도구대로 동작하는 AI 고객 상담 서비스 (프로토타입)</p>
      </div>
      <div className="grid g-3">
        {ROLES.map((r) => (
          <div className="card role-card" key={r.role}>
            <h3>{r.title}</h3>
            <div className="desc">{r.desc}</div>
            {users.filter((u) => u.role === r.role).map((u) => (
              <button key={u.id} className="acct" onClick={() => login(u.id)} disabled={u.status !== 'active'}>
                <span className="avatar">{u.name[0]}</span>
                <span><b>{u.name}</b><br /><span className="small muted">{u.company_name ?? u.email}{u.status !== 'active' ? ' · 정지됨' : ''}</span></span>
              </button>
            ))}
          </div>
        ))}
      </div>
      <p className="small muted mt-16">※ 프로토타입은 비밀번호 없이 데모 계정으로 로그인합니다. 데이터 초기화: backend/data 폴더 삭제 후 백엔드 재시작.</p>
    </>
  )
}
