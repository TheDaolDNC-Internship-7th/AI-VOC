// 업체 표시용 공통 요소: 업종 아이콘, 업체 색, 상담 가능 여부.
import { Icon, type IconName } from '../components/ui'

/** 업종 이름으로 아이콘을 고른다. 업종은 업체가 자유롭게 쓰는 글자라 단어로 판단한다. */
export function categoryIcon(category: string): IconName {
  const c = category ?? ''
  if (/반려|동물|펫/.test(c)) return 'heart'
  if (/가전|전자|AS/i.test(c)) return 'washer'
  if (/의료|치과|병원|의원/.test(c)) return 'tooth'
  if (/통신|인터넷|와이파이/.test(c)) return 'wifi'
  if (/의류|패션|쇼핑|옷/.test(c)) return 'shirt'
  return 'store'
}

// 업체마다 고정 색 (id 순환). 글자색은 항상 진한 쪽을 써서 대비를 지킨다.
const TINTS = [
  ['#eef2ff', '#4338ca'], ['#ecfdf5', '#047857'], ['#fff7ed', '#c2410c'],
  ['#fdf2f8', '#be185d'], ['#f0f9ff', '#0369a1'], ['#fefce8', '#a16207'],
]
export function tint(id: number): { background: string; color: string } {
  const [background, color] = TINTS[Math.abs(id) % TINTS.length]
  return { background, color }
}

export function CompanyAvatar({ id, category, size = 36 }: { id: number; category: string; size?: number }) {
  return (
    <span className="co-avatar" style={{ ...tint(id), width: size, height: size, borderRadius: size * 0.3 }} aria-hidden="true">
      <Icon name={categoryIcon(category)} size={Math.round(size * 0.5)} />
    </span>
  )
}

/** 지금 상담 시간인지 (closed_days: 0=월 … 6=일). 시간 정보가 없으면 null. */
export function isOpenNow(c: { open_time?: string; close_time?: string; closed_days?: number[] }, now = new Date()): boolean | null {
  if (!c.open_time || !c.close_time) return null
  const weekday = (now.getDay() + 6) % 7
  if (c.closed_days?.includes(weekday)) return false
  const hm = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
  return hm >= c.open_time && hm < c.close_time
}

export function OpenStatus({ c }: { c: { open_time?: string; close_time?: string; closed_days?: number[] } }) {
  const open = isOpenNow(c)
  if (open === null) return null
  return (
    <span className={`open-status ${open ? 'on' : ''}`}>
      <i aria-hidden="true" />{open ? '상담 시간' : '상담 시간 외'} · {c.open_time}–{c.close_time}
    </span>
  )
}
