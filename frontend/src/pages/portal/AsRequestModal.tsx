import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { AsRequest } from '../../api/types'
import { Badge, Icon, Modal } from '../../components/ui'
import { AS_STATUS, fmt } from '../../lib/format'
import { go } from '../../lib/router'

/** 사이드바 'AS 접수' 상세. 열면 서버가 새 회신 표시(점)를 지운다. */
export default function AsRequestModal({ id, onClose, onSeen }: { id: number; onClose: () => void; onSeen: () => void }) {
  const [r, setR] = useState<AsRequest | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    api.get<AsRequest>(`/api/customer/as-requests/${id}`).then((x) => { setR(x); onSeen() }).catch((e) => setErr((e as Error).message))
  }, [id, onSeen])
  const [label, tone] = r ? AS_STATUS[r.status] ?? [r.status_label, ''] : ['', '']

  return (
    <Modal title={<span className="row" style={{ gap: 8 }}><Icon name="listChecks" size={18} />AS 접수 상세</span>} onClose={onClose} width={520}>
      {err && <div className="notice"><Icon name="info" size={16} />{err}</div>}
      {!r && !err && <div className="state-card"><span className="spinner" />불러오는 중…</div>}
      {r && (
        <div className="stack">
          <div className="row" style={{ gap: 8 }}><b>{r.company_name}</b><Badge tone={tone}>{label}</Badge><span className="spacer" /><span className="muted small">{r.created_at.slice(0, 16)} 접수</span></div>
          <dl className="as-dl">
            <dt>접수번호</dt><dd className="mono">{r.receipt_no}</dd>
            {r.product && <><dt>제품·모델</dt><dd>{r.product}</dd></>}
            {r.symptom && <><dt>증상</dt><dd>{r.symptom}</dd></>}
            {r.contact_masked && <><dt>연락처</dt><dd>{r.contact_masked}</dd></>}
            {r.result && <><dt>처리 결과</dt><dd>{r.result}</dd></>}
            {(r.charge || r.cost != null) && <><dt>비용</dt><dd>{[r.charge, r.cost != null ? `${fmt(r.cost)}원` : ''].filter(Boolean).join(' · ')}</dd></>}
          </dl>
          <div>
            <div className="lbl">상태 변경 이력</div>
            <ol className="as-history">
              {[...r.history].reverse().map((h, i) => (
                <li key={i}><Badge tone={AS_STATUS[h.status]?.[1]}>{AS_STATUS[h.status]?.[0] ?? h.status}</Badge>
                  <span className="muted small">{h.at.slice(0, 16)}</span>{h.result && <div className="small">{h.result}</div>}</li>
              ))}
            </ol>
          </div>
          <p className="muted small" style={{ margin: 0 }}>AS 처리는 {r.company_name}에서 합니다. 처리 상태는 업체가 알려 온 내용입니다.</p>
          <div className="row"><span className="spacer" />
            {r.conversation_id && <button className="btn" onClick={() => { onClose(); go(`/chat/${r.conversation_id}`) }}><Icon name="message" size={15} />관련 상담 보기</button>}
            <button className="btn primary" onClick={onClose}>닫기</button></div>
        </div>
      )}
    </Modal>
  )
}
