import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import type { AsRequest } from '../../api/types'
import AccountMenu, { type Account } from '../../components/AccountMenu'
import { Icon, useToast } from '../../components/ui'
import { go } from '../../lib/router'
import { MOBILE, useMediaQuery } from '../../lib/useMediaQuery'
import type { PublicCompany } from '../../lib/routerAgent'
import CompanyChat from './CompanyChat'
import AsRequestModal from './AsRequestModal'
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
  // 모바일(≤640px): 사이드바 대신 위쪽 ☰ 버튼으로 여는 서랍. 데스크톱·태블릿은 지금처럼 접기/펴기.
  const mobile = useMediaQuery(MOBILE)
  const [drawer, setDrawer] = useState(false)
  const menuBtn = useRef<HTMLButtonElement>(null)
  const closeDrawer = useCallback(() => { setDrawer(false); menuBtn.current?.focus() }, [])  // 닫기·Esc·바깥 누르기: ☰ 로 포커스 복귀
  const toast = useToast()
  const loggedIn = !!account.user  // 고객·업체 사용자·관리자 모두 상담하고 기록을 남긴다

  const toggle = () => setOpen((o) => { localStorage.setItem(SIDE_KEY, o ? 'closed' : 'open'); return !o })

  useEffect(() => { api.get<PublicCompany[]>('/api/public/companies').then(setCompanies).catch((e) => toast(e.message, true)) }, [toast])
  const loadConvs = useCallback(() => {
    if (!loggedIn) { setConvs([]); return }
    api.get<ConvItem[]>('/api/customer/conversations').then(setConvs).catch(() => setConvs([]))
  }, [loggedIn])
  useEffect(() => { loadConvs() }, [loadConvs, account.user?.id])

  // 사이드바 'AS 접수': 업체 회신은 서버에 쌓이므로, 다시 불러올 때·화면에 돌아올 때 확인한다.
  // 처리 중인 접수가 있으면 화면을 보고 있는 동안 20초마다 확인한다.
  const [asReqs, setAsReqs] = useState<AsRequest[]>([])
  const [asOpen, setAsOpen] = useState<number | null>(null)
  const loadAs = useCallback(() => {
    if (!loggedIn) { setAsReqs([]); return }
    api.get<AsRequest[]>('/api/customer/as-requests').then(setAsReqs).catch(() => setAsReqs([]))
  }, [loggedIn])
  useEffect(() => { loadAs() }, [loadAs, account.user?.id])
  const waiting = asReqs.some((r) => r.status === 'received' || r.status === 'in_progress')
  useEffect(() => {
    const onBack = () => { if (document.visibilityState === 'visible') loadAs() }
    addEventListener('focus', onBack); document.addEventListener('visibilitychange', onBack)
    const t = waiting ? setInterval(() => { if (document.visibilityState === 'visible') loadAs() }, 20000) : undefined
    return () => { removeEventListener('focus', onBack); document.removeEventListener('visibilitychange', onBack); if (t) clearInterval(t) }
  }, [loadAs, waiting])
  const onSent = useCallback(() => { loadConvs(); loadAs() }, [loadConvs, loadAs])

  useEffect(() => { setDrawer(false) }, [hash, mobile])   // 화면 이동·폭 변경 시 서랍 닫기
  useEffect(() => {
    if (!drawer) return
    document.querySelector<HTMLElement>('#portal-side button')?.focus()
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') closeDrawer() }
    addEventListener('keydown', esc)
    return () => removeEventListener('keydown', esc)
  }, [drawer, closeDrawer])

  const m = hash.match(/^\/chat\/(new\/)?(\d+)$/)
  useEffect(() => { if (hash !== '/') setRouterMsgs([]) }, [hash])
  const companyId = m && m[1] ? Number(m[2]) : null
  const convId = m && !m[1] ? Number(m[2]) : null

  return (
    <div className={`portal ${open && !mobile ? 'side-open' : ''} ${mobile ? 'is-mobile' : ''}`}>
      {mobile && drawer && <div className="drawer-bg" onClick={closeDrawer} aria-hidden="true" />}
      {(!mobile || drawer) && (
        <Sidebar open={mobile || open} onToggle={mobile ? closeDrawer : toggle} drawer={mobile} onNavigate={() => setDrawer(false)}
          companies={companies} convs={convs} user={account.user} onLogin={account.onLogin}
          activeConv={convId} activeCompany={companyId} onConvsChange={loadConvs} onNew={() => setRouterMsgs([])}
          asRequests={asReqs} onAsOpen={setAsOpen} />
      )}
      <section className="portal-main" inert={mobile && drawer ? true : undefined}>
        {mobile ? (
          <header className="mobile-bar">
            <button ref={menuBtn} className="icon-btn" aria-label="메뉴 열기" aria-expanded={drawer} aria-controls="portal-side" onClick={() => setDrawer(true)}>
              <Icon name="panel" size={22} />
            </button>
            <button className="brand" onClick={() => { setRouterMsgs([]); go('/') }} aria-label="AI VOC 처음으로">
              <span className="brand-mark sm"><Icon name="sparkles" size={13} /></span>AI VOC
            </button>
            <span className="spacer" />
            <AccountMenu account={account} />
          </header>
        ) : <div className="portal-top"><AccountMenu account={account} /></div>}
        {companyId || convId
          ? <CompanyChat key={hash} companyId={companyId} convId={convId} companies={companies} account={account} onSent={onSent} />
          : <RouterChat companies={companies} messages={routerMsgs} setMessages={setRouterMsgs} />}
      </section>
      {asOpen != null && <AsRequestModal id={asOpen} onClose={() => setAsOpen(null)} onSeen={loadAs} />}
    </div>
  )
}
