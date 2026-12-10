import { useEffect, useState } from 'react'
import { getUser, setUser } from './api/client'
import type { User } from './api/types'
import LoginModal from './components/LoginModal'
import { useToast } from './components/ui'
import { clearChatSession } from './lib/chatSession'
import { go, useHash } from './lib/router'
import ManageShell, { manageHome } from './pages/manage/ManageShell'
import Portal from './pages/portal/Portal'

// 화면 구조
//   #/                     대문 (누구나 같은 화면): 라우팅 AI 채팅 + 왼쪽 업체 선택·대화 기록
//   #/chat/new/{업체id}     업체 AI 상담원과 새 상담 (보내기 전까지는 대화가 만들어지지 않음)
//   #/chat/{대화id}         저장된 상담 이어 보기 (고객 로그인)
//   #/manage/...            업체·시스템 관리 화면 — 로그인 후 오른쪽 위 계정 메뉴에서 들어간다
export default function App() {
  const [user, setU] = useState<User | null>(getUser())
  const [hash] = useHash()
  const [loginOpen, setLoginOpen] = useState(false)

  const toast = useToast()

  useEffect(() => { clearChatSession() }, [])

  // 로그인·로그아웃하면 화면을 처음 상태로 되돌린다: 이 탭의 상담 상태(비회원 대화·라우팅 대화·넘길 문의)를 비우고,
  // 대문 첫 화면으로 간다. 대문은 사용자별 key 로 다시 그려져 사이드바 기록·입력 내용도 새로 시작한다.
  const resetScreen = () => { clearChatSession(); go('/') }
  const login = (u: User) => {
    setUser(u); setU(u); setLoginOpen(false)
    resetScreen()
    toast(`${u.name}님, 로그인했습니다.`)
  }
  const logout = () => { setUser(null); setU(null); resetScreen() }

  // 예전 주소(#/customer/…, #/company/…, #/admin/…)로 들어오면 새 구조로 보낸다.
  useEffect(() => {
    if (hash.startsWith('/customer')) go('/')
    else if (hash.startsWith('/company/') || hash.startsWith('/admin/')) go('/manage' + hash)
  }, [hash])

  const isManage = hash.startsWith('/manage')
  // 관리 화면은 해당 역할만. 로그아웃 상태거나 역할이 다르면 대문으로.
  useEffect(() => {
    if (isManage && (!user || !manageHome(user))) go('/')
  }, [isManage, user])

  const account = { user, onLogin: () => setLoginOpen(true), onLogout: logout }
  return (
    <>
      {isManage && user && manageHome(user)
        ? <ManageShell user={user} hash={hash} account={account} />
        : <Portal key={user?.id ?? 'guest'} hash={hash} account={account} />}
      {loginOpen && <LoginModal onLogin={login} onClose={() => setLoginOpen(false)} />}
    </>
  )
}
