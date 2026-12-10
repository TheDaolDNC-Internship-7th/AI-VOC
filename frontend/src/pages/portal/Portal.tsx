import { useCallback, useEffect, useState } from 'react'
import { api } from '../../api/client'
import AccountMenu, { type Account } from '../../components/AccountMenu'
import { useToast } from '../../components/ui'
import type { PublicCompany } from '../../lib/routerAgent'
import CompanyChat from './CompanyChat'
import RouterChat, { type RouterMsg } from './RouterChat'
import Sidebar, { type ConvItem } from './Sidebar'

const SIDE_KEY = 'voc.side'

// 대문: 로그인 여부와 상관없이 모두 같은 화면. 왼쪽 사이드바(접기/펴기) + 가운데 채팅 + 오른쪽 위 계정.
export default function Portal({ hash, account }: { hash: string; account: Account }) {
  const [open, setOpen] = useState(() => localStorage.getItem(SIDE_KEY) !== 'closed')  // 기본은 열림
  const [companies, setCompanies] = useState<PublicCompany[]>([])
  const [convs, setConvs] = useState<ConvItem[]>([])
  // 라우팅 AI 대화는 저장하지 않는다 (업체 상담으로 넘어가면 업체 대화가 저장됨). 사이드바를 오가도 유지되게 여기서 들고 있는다.
  const [routerMsgs, setRouterMsgs] = useState<RouterMsg[]>([])
  const toast = useToast()
  const loggedIn = !!account.user  // 고객·업체 사용자·관리자 모두 상담하고 기록을 남긴다

  const toggle = () => setOpen((o) => { localStorage.setItem(SIDE_KEY, o ? 'closed' : 'open'); return !o })

  useEffect(() => { api.get<PublicCompany[]>('/api/public/companies').then(setCompanies).catch((e) => toast(e.message, true)) }, [toast])
  const loadConvs = useCallback(() => {
    if (!loggedIn) { setConvs([]); return }
    api.get<ConvItem[]>('/api/customer/conversations').then(setConvs).catch(() => setConvs([]))
  }, [loggedIn])
  useEffect(() => { loadConvs() }, [loadConvs, account.user?.id])

  const m = hash.match(/^\/chat\/(new\/)?(\d+)$/)
  const companyId = m && m[1] ? Number(m[2]) : null
  const convId = m && !m[1] ? Number(m[2]) : null

  return (
    <div className={`portal ${open ? 'side-open' : ''}`}>
      <Sidebar open={open} onToggle={toggle} companies={companies} convs={convs} user={account.user} onLogin={account.onLogin}
        activeConv={convId} activeCompany={companyId} onConvsChange={loadConvs} onNew={() => setRouterMsgs([])} />
      <section className="portal-main">
        <div className="portal-top"><AccountMenu account={account} /></div>
        {companyId || convId
          ? <CompanyChat key={hash} companyId={companyId} convId={convId} companies={companies} account={account} onSent={loadConvs} />
          : <RouterChat companies={companies} messages={routerMsgs} setMessages={setRouterMsgs} />}
      </section>
    </div>
  )
}
