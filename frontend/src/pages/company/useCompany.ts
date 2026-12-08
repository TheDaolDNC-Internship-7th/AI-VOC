import { useCallback, useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { Company } from '../../api/types'

export function useCompany() {
  const [c, setC] = useState<Company | null>(null)
  const reload = useCallback(() => api.get<Company>('/api/company/me').then(setC), [])
  useEffect(() => { reload() }, [reload])
  return { company: c, setCompany: setC, reload }
}
