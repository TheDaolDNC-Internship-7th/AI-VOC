// 이전 버전에서 sessionStorage에 남긴 비회원 대화와 업체로 넘길 문의를 비운다.
// 로그인·로그아웃할 때 불러서 이전 사용자의 화면 상태가 다음 사용자에게 보이지 않게 한다.
const PREFIXES = ['voc.guest.', 'voc.handoff.']

export function clearChatSession() {
  for (const k of Object.keys(sessionStorage)) {
    if (PREFIXES.some((p) => k.startsWith(p))) sessionStorage.removeItem(k)
  }
}
