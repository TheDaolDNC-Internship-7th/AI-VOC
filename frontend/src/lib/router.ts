// 해시 라우터: #/admin/dashboard 형식. 새로고침해도 화면 유지.
import { useEffect, useState } from 'react'

export function useHash(): [string, (h: string) => void] {
  const [hash, setHash] = useState(() => location.hash.slice(1) || '/')
  useEffect(() => {
    const on = () => setHash(location.hash.slice(1) || '/')
    addEventListener('hashchange', on)
    return () => removeEventListener('hashchange', on)
  }, [])
  return [hash, (h: string) => { location.hash = h }]
}
export const go = (h: string) => { location.hash = h }
