import { useEffect, useState } from 'react'
import { api, qs } from '../../api/client'
import { Badge, PageHead, useToast } from '../../components/ui'
import { TOOL_LABEL } from '../../lib/format'
import { go } from '../../lib/router'

interface Co { id: number; name: string; category: string; description: string; address: string; phone: string; open_time: string; close_time: string; tools: string[] }

export default function Companies() {
  const [rows, setRows] = useState<Co[]>([])
  const [all, setAll] = useState<Co[]>([])
  const [q, setQ] = useState('')
  const [cat, setCat] = useState('')
  const toast = useToast()
  const load = () => api.get<Co[]>('/api/customer/companies' + qs({ q, category: cat })).then(setRows)
  useEffect(() => { api.get<Co[]>('/api/customer/companies').then((r) => { setAll(r); setRows(r) }).catch((e) => toast(e.message, true)) }, [toast])
  useEffect(() => { load() }, [cat])
  const cats = [...new Set(all.map((c) => c.category))]

  const start = async (id: number) => {
    try { const r = await api.post<{ id: number }>('/api/customer/conversations', { company_id: id }); go(`/customer/chat/${r.id}`) } catch (e) { toast((e as Error).message, true) }
  }
  return (
    <>
      <PageHead crumb="고객 상담 › 상담 업체 선택" title="상담 업체 선택" desc="상담할 업체를 고르면 그 업체가 등록한 매뉴얼과 설정대로 AI 상담원이 응답합니다." />
      <div className="filter-box">
        <label>업종<select className="select" value={cat} onChange={(e) => setCat(e.target.value)}><option value="">전체</option>{cats.map((c) => <option key={c}>{c}</option>)}</select></label>
        <label>업체명<input className="input" style={{ width: 280 }} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && load()} placeholder="업체명 또는 소개 검색" /></label>
        <span className="spacer" /><button className="btn primary" onClick={load}>검색</button>
      </div>
      <div className="table-meta">검색 결과 <b>&nbsp;{rows.length}</b>곳</div>
      <div className="grid g-3">
        {rows.map((c) => (
          <div className="card co-card" key={c.id}>
            <div className="row"><h3>{c.name}</h3><span className="spacer" /><Badge tone="blue">{c.category}</Badge></div>
            <div className="muted" style={{ minHeight: 42 }}>{c.description}</div>
            <div className="meta"><span>상담시간</span><span>{c.open_time} ~ {c.close_time}</span><span>전화</span><span>{c.phone}</span><span>주소</span><span>{c.address}</span></div>
            <div className="row wrap" style={{ gap: 4 }}>{c.tools.map((t) => <Badge key={t} tone="outline">{TOOL_LABEL[t] ?? t}</Badge>)}</div>
            <button className="btn primary mt-8" onClick={() => start(c.id)}>상담 시작</button>
          </div>
        ))}
      </div>
      {!rows.length && <div className="empty">조건에 맞는 업체가 없습니다.</div>}
    </>
  )
}
