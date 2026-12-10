import { useEffect, useState } from 'react'

// 화면 폭 구간 (index.css 의 @media 와 같은 값을 쓴다)
export const MOBILE = '(max-width: 640px)'

/** CSS 미디어 쿼리가 맞는지. 창 크기·회전이 바뀌면 다시 그린다. */
export function useMediaQuery(query: string): boolean {
  const [match, setMatch] = useState(() => matchMedia(query).matches)
  useEffect(() => {
    const mq = matchMedia(query)
    const on = () => setMatch(mq.matches)
    on()
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [query])
  return match
}
