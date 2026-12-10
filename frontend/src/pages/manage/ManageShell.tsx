import { useEffect, useState, type ReactNode } from 'react'
import { api } from '../../api/client'
import type { User } from '../../api/types'
import AccountMenu, { type Account } from '../../components/AccountMenu'
import { go } from '../../lib/router'
import AdminCrm from '../admin/Crm'
import AdminDashboard from '../admin/Dashboard'
import AdminLogs from '../admin/Logs'
import CompanyActivity from '../company/Activity'
import ApiRegistry from '../company/ApiRegistry'
import CompanyKnowledge from '../company/Knowledge'
import CompanySetup from '../company/Setup'

type Tab = { path: string; label: string; render: () => ReactNode }

const TABS: Record<'company' | 'admin', Tab[]> = {
  company: [
    { path: '/manage/company/setup', label: '업체 설정', render: () => <CompanySetup /> },
    { path: '/manage/company/knowledge', label: '지식 등록', render: () => <CompanyKnowledge /> },
    { path: '/manage/company/api', label: 'API 등록', render: () => <ApiRegistry /> },
    // 와이어프레임에는 없지만 기존 기능(상담·예약 기록)을 잃지 않도록 남긴 탭
    { path: '/manage/company/activity', label: '상담 현황', render: () => <CompanyActivity /> },
  ],
  admin: [
    { path: '/manage/admin/dashboard', label: '사용 모델 현황', render: () => <AdminDashboard /> },
    { path: '/manage/admin/logs', label: '오류·감사 로그', render: () => <AdminLogs /> },
    { path: '/manage/admin/crm', label: 'CRM', render: () => <AdminCrm /> },
  ],
}

/** 계정 메뉴의 관리 화면 바로가기. 고객은 관리 화면이 없다. */
export function manageHome(user: User): { path: string; label: string } | null {
  if (user.role === 'company') return { path: TABS.company[0].path, label: '업체 설정' }
  if (user.role === 'admin') return { path: TABS.admin[0].path, label: '시스템 관리' }
  return null
}

export default function ManageShell({ user, hash, account }: { user: User; hash: string; account: Account }) {
  const tabs = TABS[user.role as 'company' | 'admin']
  const current = tabs.find((t) => hash === t.path || hash.startsWith(t.path + '/'))
  const [mode, setMode] = useState('')
  useEffect(() => { if (!current) go(tabs[0].path) }, [current, tabs])
  useEffect(() => {
    api.get<{ ai_mode: string; embedding: string }>('/api/health')
      .then((h) => setMode(`AI ${h.ai_mode} · 임베딩 ${h.embedding}`)).catch(() => setMode('백엔드 연결 안 됨'))
  }, [])

  return (
    <div className="manage">
      <header className="manage-bar">
        <span className="manage-title" title="상담 화면(대문)으로" onClick={() => go('/')}>
          {user.role === 'company' ? user.company_name : '시스템 관리'}
        </span>
        <nav className="manage-tabs">
          {tabs.map((t) => (
            <button key={t.path} className={current?.path === t.path ? 'on' : ''} onClick={() => go(t.path)}>{t.label}</button>
          ))}
        </nav>
        <span className="spacer" />
        {mode && <span className="mode-chip">{mode}</span>}
        <AccountMenu account={account} inManage />
      </header>
      <main className="manage-main"><div className="inner">
        {current && <div key={current.path}>{current.render()}</div>}
      </div></main>
    </div>
  )
}
