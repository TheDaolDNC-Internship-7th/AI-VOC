export const fmt = (n: number | null | undefined) => (n ?? 0).toLocaleString('ko-KR')

export function compact(n: number): string {
  if (n >= 1e8) return (n / 1e8).toFixed(1) + '억'
  if (n >= 1e4) return (n / 1e4).toFixed(1) + '만'
  return fmt(n)
}

export const hhmm = (ts?: string | null) => (ts ? ts.slice(11, 16) : '')
export const ymd = (ts?: string | null) => (ts ? ts.slice(0, 10) : '')

export const ROLE_LABEL: Record<string, string> = { admin: '시스템 관리자', company: '업체', customer: '고객', system: '시스템' }
export const TOOL_LABEL: Record<string, string> = {
  search_manual: '매뉴얼 검색', analyze_image: '이미지 인식', booking: '일정 예약',
  check_available_slots: '예약 시간 조회', create_booking: '예약 생성', list_my_bookings: '예약 조회',
  agent: '에이전트(플래너·답변)', 'agent-final': '에이전트 최종 답변', 'as-summary': 'AS 접수 증상 요약',
}
/** AS 접수 상태: [표시 이름, 배지 색] */
export const AS_STATUS: Record<string, [string, string]> = {
  received: ['접수', 'blue'], in_progress: ['처리 중', 'warn'], done: ['완료', 'ok'], canceled: ['취소', 'err'],
}
export const COMPANY_STATUS: Record<string, [string, string]> = {
  active: ['운영중', 'ok'], pending: ['승인대기', 'warn'], suspended: ['이용정지', 'err'],
}
export const WEEKDAYS = ['월', '화', '수', '목', '금', '토', '일']
