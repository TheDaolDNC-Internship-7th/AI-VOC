import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { ColumnChart, HBars } from '../../components/charts'
import { Badge, PageHead, Seg } from '../../components/ui'
import { compact, fmt, TOOL_LABEL } from '../../lib/format'
import { go } from '../../lib/router'

interface Dash {
  kpi: { companies: number; companies_pending: number; customers: number; today_chats: number; month_calls: number; month_tokens: number; month_error_rate: number }
  daily: { date: string; calls: number; tokens: number; errors: number; avg_ms: number }[]
  by_model: { model: string; kind: string; calls: number; tokens: number; errors: number; avg_ms: number }[]
  by_tool: { tool: string; calls: number }[]
  by_company: { name: string; calls: number }[]
  models: { role: string; kind: string; model: string; endpoint: string }[]
  ai_mode: string
  recent_errors: { ts: string; level: string; actor_name: string; action: string; detail: string }[]
}
type Metric = 'calls' | 'tokens' | 'errors' | 'avg_ms'
const METRICS: [Metric, string][] = [['calls', '호출 수'], ['tokens', '토큰'], ['errors', '오류'], ['avg_ms', '평균 응답시간']]
const UNIT: Record<Metric, string> = { calls: '회', tokens: '', errors: '건', avg_ms: 'ms' }
// 모델 종류 = 고정 순서 계열색 (chat→1, vision→2, embedding→3)
const KIND_COLOR: Record<string, string> = { chat: 'var(--series-1)', vision: 'var(--series-2)', embedding: 'var(--series-3)' }
const KIND_LABEL: Record<string, string> = { chat: '대화(LLM)', vision: '이미지 인식', embedding: '임베딩' }

export default function Dashboard() {
  const [days, setDays] = useState(14)
  const [metric, setMetric] = useState<Metric>('calls')
  const [d, setD] = useState<Dash | null>(null)
  useEffect(() => { api.get<Dash>(`/api/admin/dashboard?days=${days}`).then(setD) }, [days])
  if (!d) return <div className="empty">불러오는 중…</div>
  const month = new Date().getMonth() + 1

  return (
    <>
      <PageHead crumb="시스템 관리 › 사용 모델 현황" title="사용 모델 현황"
        right={<Seg items={[[7, '7일'], [14, '14일'], [30, '30일']]} value={days} onChange={setDays} />} />
      <div className="notice">대시보드의 과거 사용량은 데모용 샘플 데이터입니다. 상담 채팅을 하면 실제 호출 기록이 더해집니다.</div>

      <div className="kpi-banner">
        <div className="kpi-head"><div className="t">종합 현황정보</div><div className="v">{month}<small>월(당월)</small></div></div>
        <div className="kpi"><div className="t">운영 업체 수</div><div className="v">{fmt(d.kpi.companies)}<small className="s"> 곳</small></div><div className="s">승인 대기 {d.kpi.companies_pending}곳</div></div>
        <div className="kpi"><div className="t">당월 모델 호출 수</div><div className="v">{fmt(d.kpi.month_calls)}</div><div className="s">고객 {fmt(d.kpi.customers)}명 · 오늘 상담 {fmt(d.kpi.today_chats)}건</div></div>
        <div className="kpi"><div className="t">당월 사용 토큰 수</div><div className="v">{compact(d.kpi.month_tokens)}</div><div className="s">입력 + 출력</div></div>
        <div className="kpi"><div className="t">당월 모델 오류율</div><div className="v">{d.kpi.month_error_rate}%</div><div className="s">호출 실패 / 전체 호출</div></div>
      </div>

      <div className="grid g-main-side">
        <div className="card tint">
          <div className="card-title">기간별 사용량<span className="right"><Seg items={METRICS} value={metric} onChange={setMetric} /></span></div>
          <ColumnChart data={d.daily.map((x) => ({ label: x.date.slice(5).replace('-', '/'), sub: x.date, value: x[metric] }))} unit={UNIT[metric]} />
        </div>
        <div className="card">
          <div className="card-title">사용 중인 모델<span className="right"><Badge tone={d.ai_mode === 'fake' ? 'warn' : 'ok'}>{d.ai_mode === 'fake' ? '가짜 AI 모드' : '실제 모델 연결'}</Badge></span></div>
          {d.models.map((m) => (
            <div key={m.role} style={{ padding: '10px 0', borderBottom: '1px solid var(--border)' }}>
              <div className="row"><i style={{ width: 10, height: 10, borderRadius: 3, background: KIND_COLOR[m.kind] }} /><b>{m.role}</b></div>
              <div className="small" style={{ marginLeft: 18 }}>{m.model} <span className="muted">· {m.endpoint}</span></div>
            </div>
          ))}
          <p className="small muted mt-8">모델 교체: backend/config.yaml 의 ai / embedding 항목 (코드 수정 불필요)</p>
        </div>
      </div>

      <div className="grid g-2 mt-16">
        <div className="card">
          <div className="card-title">모델별 사용현황<span className="right legend">{Object.entries(KIND_LABEL).map(([k, v]) => <span key={k}><i style={{ background: KIND_COLOR[k] }} />{v}</span>)}</span></div>
          <table className="tbl">
            <thead><tr><th>모델</th><th>종류</th><th>호출</th><th>토큰</th><th>오류</th><th>평균 응답</th></tr></thead>
            <tbody>{d.by_model.map((m) => (
              <tr key={m.model + m.kind}>
                <td className="l"><i style={{ display: 'inline-block', width: 8, height: 8, borderRadius: 2, marginRight: 6, background: KIND_COLOR[m.kind] }} />{m.model}</td>
                <td>{KIND_LABEL[m.kind] ?? m.kind}</td><td className="num">{fmt(m.calls)}</td><td className="num">{compact(m.tokens)}</td>
                <td className="num">{m.errors ? <Badge tone="err">{m.errors}</Badge> : 0}</td><td className="num">{fmt(m.avg_ms)}ms</td>
              </tr>
            ))}</tbody>
          </table>
          <div className="mt-16"><HBars rows={d.by_model.map((m) => ({ label: m.model + ' · ' + (KIND_LABEL[m.kind] ?? m.kind), key: m.kind, value: m.calls }))} unit="회" colorOf={(k) => KIND_COLOR[k]} /></div>
        </div>
        <div className="stack">
          <div className="card">
            <div className="card-title">에이전트 도구 호출 분포</div>
            <HBars rows={d.by_tool.map((t) => ({ label: TOOL_LABEL[t.tool] ?? t.tool, value: t.calls }))} unit="회" />
          </div>
          <div className="card">
            <div className="card-title">업체별 모델 호출</div>
            <HBars rows={d.by_company.map((c) => ({ label: c.name, value: c.calls }))} unit="회" />
          </div>
          <div className="card">
            <div className="card-title">최근 오류·경고<span className="right"><a onClick={() => go('/manage/admin/logs')} style={{ cursor: 'pointer' }}>더보기 ›</a></span></div>
            {d.recent_errors.length ? d.recent_errors.map((e, i) => (
              <div key={i} className="row small" style={{ padding: '6px 0', borderBottom: '1px solid var(--border)' }}>
                <Badge tone={e.level === 'ERROR' ? 'err' : 'warn'}>{e.level}</Badge>
                <span className="ellipsis" style={{ flex: 1 }}>{e.action} — {e.detail}</span>
                <span className="muted">{e.ts.slice(5, 16)}</span>
              </div>
            )) : <div className="empty">오류가 없습니다.</div>}
          </div>
        </div>
      </div>
    </>
  )
}
