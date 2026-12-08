import { useEffect, useState, type ReactNode } from 'react'
import { api, getUser, setUser } from './api/client'
import type { Role, User } from './api/types'
import { ROLE_LABEL } from './lib/format'
import { go, useHash } from './lib/router'
import Login from './pages/Login'
import AdminDashboard from './pages/admin/Dashboard'
import AdminLogs from './pages/admin/Logs'
import AdminCrm from './pages/admin/Crm'
import CompanyProfile from './pages/company/Profile'
import CompanySettings from './pages/company/Settings'
import CompanyKnowledge from './pages/company/Knowledge'
import CompanyActivity from './pages/company/Activity'
import CustomerCompanies from './pages/customer/Companies'
import CustomerChat from './pages/customer/Chat'

type Route = { path: string; label: string; render: (sub: string) => ReactNode }

const MENUS: Record<Role, Route[]> = {
  admin: [
    { path: '/admin/dashboard', label: '사용 모델 현황', render: () => <AdminDashboard /> },
    { path: '/admin/logs', label: '오류·감사 로그', render: () => <AdminLogs /> },
    { path: '/admin/crm', label: 'CRM (업체·사용자)', render: () => <AdminCrm /> },
  ],
  company: [
    { path: '/company/profile', label: '업체 기본 정보', render: () => <CompanyProfile /> },
    { path: '/company/settings', label: '상담 설정', render: () => <CompanySettings /> },
    { path: '/company/knowledge', label: '지식(매뉴얼) 관리', render: () => <CompanyKnowledge /> },
    { path: '/company/activity', label: '상담·예약 현황', render: () => <CompanyActivity /> },
  ],
  customer: [
    { path: '/customer/companies', label: '상담 업체 선택', render: () => <CustomerCompanies /> },
    { path: '/customer/chat', label: '상담 채팅·내역', render: (sub) => <CustomerChat convId={Number(sub) || null} /> },
  ],
}

export default function App() {
  const [user, setU] = useState<User | null>(getUser())
  const [hash] = useHash()
  const [mode, setMode] = useState('')

  useEffect(() => { api.get<{ ai_mode: string; embedding: string }>('/api/health').then((h) => setMode(`AI: ${h.ai_mode} · 임베딩: ${h.embedding}`)).catch(() => setMode('백엔드 연결 안 됨')) }, [])

  const login = (u: User) => { setUser(u); setU(u); go(MENUS[u.role][0].path) }
  const logout = () => { setUser(null); setU(null); go('/') }

  const routes = user ? MENUS[user.role] : []
  const current = routes.find((r) => hash === r.path || hash.startsWith(r.path + '/'))
  useEffect(() => { if (user && !current) go(routes[0].path) }, [user, current, routes])
  const sub = current ? hash.slice(current.path.length + 1) : ''

  return (
    <>
      <div className="util-bar"><div className="inner">
        <span>교육용 프로토타입 — 실제 서비스가 아닙니다</span>
        {mode && <span className="mode-badge">{mode}</span>}
        <span className="spacer" />
        {user ? <>
          <span>{user.name} 님 ({ROLE_LABEL[user.role]}{user.company_name ? ` · ${user.company_name}` : ''})</span>
          <button onClick={logout}>로그아웃 · 계정 전환</button>
        </> : <span>데모 계정을 선택해 로그인하세요</span>}
      </div></div>
      <header className="header"><div className="inner">
        <div className="logo" onClick={() => go(user ? routes[0].path : '/')}><span className="logo-mark">VOC</span>AI 상담 플랫폼</div>
        {user && <nav className="gnb">{routes.map((r) => (
          <button key={r.path} className={current?.path === r.path ? 'on' : ''} onClick={() => go(r.path)}>{r.label}</button>
        ))}</nav>}
        {user && <span className="role-chip">{ROLE_LABEL[user.role]} 화면</span>}
      </div></header>
      <main><div className="inner">
        {!user ? <Login onLogin={login} /> : current ? <div key={current.path}>{current.render(sub)}</div> : null}
      </div></main>
      <footer className="footer"><div className="inner">
        <span>AI VOC 상담 플랫폼 · 멀티 업체 RAG 상담 에이전트 프로토타입</span>
        <span>API 문서: <a href="http://127.0.0.1:8000/docs" target="_blank" rel="noreferrer">/docs</a></span>
      </div></footer>
    </>
  )
}
