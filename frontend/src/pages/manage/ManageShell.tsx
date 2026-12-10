import { useEffect, type ReactNode } from 'react'
import type { User } from '../../api/types'
import AccountMenu, { type Account } from '../../components/AccountMenu'
import { Icon } from '../../components/ui'
import { go } from '../../lib/router'
import AdminCrm from '../admin/Crm'
import AdminDashboard from '../admin/Dashboard'
import AdminLogs from '../admin/Logs'
import CompanyActivity from '../company/Activity'
import ApiRegistry from '../company/ApiRegistry'
import CompanyKnowledge from '../company/Knowledge'
import CompanySetup from '../company/Setup'
import TestChat from '../company/TestChat'

type Tab = { path: string; label: string; render: () => ReactNode }

const TABS: Record<'company' | 'admin', Tab[]> = {
  company: [
    { path: '/manage/company/setup', label: '업체 설정', render: () => <CompanySetup /> },
    { path: '/manage/company/knowledge', label: '지식 등록', render: () => <CompanyKnowledge /> },
    { path: '/manage/company/api', label: 'API 등록', render: () => <ApiRegistry /> },
    // 와이어프레임에는 없지만 기존 기능(상담·예약 기록)을 잃지 않도록 남긴 탭
    { path: '/manage/company/activity', label: '상담 현황', render: () => <CompanyActivity /> },
    { path: '/manage/company/test', label: '종합 테스트', render: () => <TestChat /> },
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
  useEffect(() => { if (!current) go(tabs[0].path) }, [current, tabs])
  useEffect(() => { window.scrollTo(0, 0) }, [current?.path])

  return (
    <div className="manage">
      <header className="manage-bar">
        <button className="brand" onClick={() => go('/')} title="상담 화면(대문)으로">
          <span className="brand-mark"><Icon name="sparkles" size={16} /></span>AI VOC
        </button>
        <span className="bar-sep" aria-hidden="true" />
        <span className="workspace">{user.role === 'company' ? user.company_name : '시스템 관리'}</span>
        <nav className="manage-tabs" aria-label="관리 메뉴">
          {tabs.map((t) => (
            <button key={t.path} className={current?.path === t.path ? 'on' : ''} aria-current={current?.path === t.path ? 'page' : undefined} onClick={() => go(t.path)}>
              {t.label}
            </button>
          ))}
        </nav>
        <span className="spacer" />
        <AccountMenu account={account} inManage />
      </header>
      <main className="manage-main"><div className="inner">
        {current && <div key={current.path} className="page-enter">{current.render()}</div>}
      </div></main>
    </div>
  )
}
