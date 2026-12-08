// 외부 라이브러리 없는 SVG 차트. 단일 계열은 범례 없이 제목으로 식별, 막대는 기준선에 붙은 4px 둥근 끝, 호버 툴팁 기본 제공.
import { useState } from 'react'
import { fmt } from '../lib/format'

interface Col { label: string; value: number; sub?: string }

export function ColumnChart({ data, color = 'var(--series-1)', unit = '', height = 230 }: { data: Col[]; color?: string; unit?: string; height?: number }) {
  const [hover, setHover] = useState<number | null>(null)
  const W = 760, H = height, pl = 52, pr = 8, pt = 12, pb = 28
  const max = niceMax(Math.max(1, ...data.map((d) => d.value)))
  const iw = W - pl - pr, ih = H - pt - pb
  const bw = iw / data.length
  const barW = Math.max(4, Math.min(28, bw - 6))
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => t * max)
  const every = Math.ceil(data.length / 10)
  return (
    <div className="chart-wrap">
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="기간별 막대 차트" onMouseLeave={() => setHover(null)}>
        {ticks.map((t) => {
          const y = pt + ih - (t / max) * ih
          return (
            <g key={t}>
              <line x1={pl} x2={W - pr} y1={y} y2={y} stroke="#e8ecf3" />
              <text x={pl - 8} y={y + 4} textAnchor="end" fontSize="11" fill="#808a9c">{compactTick(t)}</text>
            </g>
          )
        })}
        {data.map((d, i) => {
          const h = (d.value / max) * ih
          const x = pl + i * bw + (bw - barW) / 2
          const y = pt + ih - h
          const r = Math.min(4, h / 2, barW / 2)
          return (
            <g key={i} onMouseEnter={() => setHover(i)}>
              <rect x={pl + i * bw} y={pt} width={bw} height={ih} fill="transparent" />
              {h > 0 && <path d={`M${x},${pt + ih} V${y + r} Q${x},${y} ${x + r},${y} H${x + barW - r} Q${x + barW},${y} ${x + barW},${y + r} V${pt + ih} Z`}
                fill={color} opacity={hover === null || hover === i ? 1 : 0.45} />}
              {i % every === 0 && <text x={pl + i * bw + bw / 2} y={H - 8} textAnchor="middle" fontSize="11" fill="#808a9c">{d.label}</text>}
            </g>
          )
        })}
        <line x1={pl} x2={W - pr} y1={pt + ih} y2={pt + ih} stroke="#c7d0de" />
      </svg>
      {hover !== null && (
        <div className="chart-tip" style={{ left: `${((pl + hover * bw + bw / 2) / W) * 100}%`, top: `${((pt + ih - (data[hover].value / max) * ih) / H) * 100}%` }}>
          {data[hover].sub ?? data[hover].label} · <b>{fmt(data[hover].value)}{unit}</b>
        </div>
      )}
    </div>
  )
}

export function HBars({ rows, unit = '', colorOf }: { rows: { label: string; value: number; key?: string }[]; unit?: string; colorOf?: (key: string) => string }) {
  const max = Math.max(1, ...rows.map((r) => r.value))
  if (!rows.length) return <div className="empty">데이터가 없습니다.</div>
  return (
    <div>
      {rows.map((r) => (
        <div className="hbar" key={r.label} title={`${r.label}: ${fmt(r.value)}${unit}`}>
          <span className="ellipsis">{r.label}</span>
          <div className="track"><div className="fill" style={{ width: `${(r.value / max) * 100}%`, background: colorOf?.(r.key ?? r.label) ?? 'var(--series-1)' }} /></div>
          <span className="val">{fmt(r.value)}{unit}</span>
        </div>
      ))}
    </div>
  )
}

function niceMax(v: number) {
  const p = 10 ** Math.floor(Math.log10(v))
  const n = v / p
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p
}
function compactTick(v: number) {
  if (v >= 1e6) return (v / 1e6).toFixed(v % 1e6 ? 1 : 0) + 'M'
  if (v >= 1e3) return (v / 1e3).toFixed(v % 1e3 ? 1 : 0) + 'K'
  return String(Math.round(v))
}
