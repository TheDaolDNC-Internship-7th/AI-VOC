import { useEffect, useState } from 'react'
import { api, qs } from '../../api/client'
import type { Page } from '../../api/types'
import { Badge, PageHead, Pager, Tabs } from '../../components/ui'
import { fmt, ROLE_LABEL } from '../../lib/format'

type Kind = 'audit' | 'error' | 'model'
interface Audit { id: number; ts: string; level: string; actor_role: string; actor_name: string; action: string; target: string; result: string; detail: string; latency_ms: number | null }
interface ModelErr { ts: string; model: string; kind: string; tool: string; latency_ms: number; error: string; company: string }

const SIZE = 15

export default function Logs() {
  const [kind, setKind] = useState<Kind>('audit')
  const [q, setQ] = useState('')
  const [level, setLevel] = useState('')
  const [role, setRole] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<Page<Audit | ModelErr>>({ total: 0, rows: [] })
  const [applied, setApplied] = useState(0)

  useEffect(() => {
    api.get<Page<Audit | ModelErr>>('/api/admin/logs' + qs({ kind, q, level: kind === 'model' ? '' : level, role: kind === 'model' ? '' : role, page, size: SIZE })).then(setData)
  }, [kind, page, applied])

  const search = () => { setPage(1); setApplied((n) => n + 1) }

  return (
    <>
      <PageHead crumb="시스템 관리 › 오류·감사 로그" title="오류·감사 로그" desc="누가·언제·무엇을 요청했고 결과(성공/실패)와 소요 시간이 어땠는지 기록합니다. 모델 호출 실패는 별도 탭에서 확인합니다." />
      <Tabs items={[['audit', '감사 로그 (전체)'], ['error', '오류·경고'], ['model', '모델 호출 실패']]} value={kind} onChange={(k) => { setKind(k); setPage(1) }} />
      <div className="filter-box">
        {kind !== 'model' && <>
          <label>레벨<select className="select" value={level} onChange={(e) => setLevel(e.target.value)}><option value="">전체</option><option>INFO</option><option>WARN</option><option>ERROR</option></select></label>
          <label>사용자 유형<select className="select" value={role} onChange={(e) => setRole(e.target.value)}><option value="">전체</option><option value="admin">시스템 관리자</option><option value="company">업체</option><option value="customer">고객</option><option value="system">시스템</option></select></label>
        </>}
        <label>검색어<input className="input" style={{ width: 280 }} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && search()} placeholder={kind === 'model' ? '모델명, 오류 내용' : '행위, 대상, 내용, 사용자'} /></label>
        <span className="spacer" />
        <button className="btn" onClick={() => { setQ(''); setLevel(''); setRole(''); search() }}>초기화</button>
        <button className="btn primary" onClick={search}>조회</button>
      </div>
      <div className="table-meta">검색 결과 <b>&nbsp;{fmt(data.total)}</b>건</div>
      {kind === 'model' ? (
        <table className="tbl">
          <thead><tr><th style={{ width: 150 }}>일시</th><th>업체</th><th>모델</th><th>종류</th><th>도구</th><th>소요</th><th>오류 내용</th></tr></thead>
          <tbody>{(data.rows as ModelErr[]).map((r, i) => (
            <tr key={i}><td>{r.ts}</td><td>{r.company ?? '-'}</td><td>{r.model}</td><td>{r.kind}</td><td>{r.tool ?? '-'}</td><td className="num">{fmt(r.latency_ms)}ms</td><td className="l"><span className="badge err">실패</span> {r.error}</td></tr>
          ))}</tbody>
        </table>
      ) : (
        <table className="tbl">
          <thead><tr><th style={{ width: 150 }}>일시</th><th>레벨</th><th>사용자</th><th>행위</th><th>대상</th><th>결과</th><th>소요</th><th>내용</th></tr></thead>
          <tbody>{(data.rows as Audit[]).map((r) => (
            <tr key={r.id}>
              <td>{r.ts}</td>
              <td><Badge tone={r.level === 'ERROR' ? 'err' : r.level === 'WARN' ? 'warn' : ''}>{r.level}</Badge></td>
              <td>{r.actor_name}<div className="small muted">{ROLE_LABEL[r.actor_role] ?? r.actor_role}</div></td>
              <td><code>{r.action}</code></td>
              <td className="l ellipsis" style={{ maxWidth: 180 }}>{r.target}</td>
              <td>{r.result === 'ok' ? <Badge tone="ok">성공</Badge> : <Badge tone="err">실패</Badge>}</td>
              <td className="num">{r.latency_ms != null ? `${fmt(r.latency_ms)}ms` : '-'}</td>
              <td className="l ellipsis" title={r.detail}>{r.detail}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
      {!data.rows.length && <div className="empty">조회된 로그가 없습니다.</div>}
      <Pager page={page} total={data.total} size={SIZE} onChange={setPage} />
    </>
  )
}
