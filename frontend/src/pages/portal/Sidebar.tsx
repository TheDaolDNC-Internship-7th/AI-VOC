import { useMemo, useState } from 'react'
import { api } from '../../api/client'
import { Icon, useToast } from '../../components/ui'
import { go } from '../../lib/router'
import type { PublicCompany } from '../../lib/routerAgent'

export interface ConvItem { id: number; title: string; company_id: number; company_name: string; updated_at: string; last_message: string }

interface Props {
  open: boolean; onToggle: () => void; companies: PublicCompany[]; convs: ConvItem[]
  loggedIn: boolean; isCustomer: boolean; activeConv: number | null; activeCompany: number | null
  onConvsChange: () => void; onNew: () => void
}

function PanelIcon() {
  return <svg width="22" height="16" viewBox="0 0 22 16" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
    <rect x="1" y="1" width="20" height="14" rx="7" /><path d="M8 1v14" /></svg>
}

export default function Sidebar(p: Props) {
  const [q, setQ] = useState('')
  const [folded, setFolded] = useState<Set<string>>(new Set())
  const [editId, setEditId] = useState<number | null>(null)
  const [editTitle, setEditTitle] = useState('')
  const toast = useToast()

  const term = q.trim().toLowerCase()
  const groups = useMemo(() => {
    const hit = (c: PublicCompany) => !term || `${c.name} ${c.category} ${c.description}`.toLowerCase().includes(term)
    const map = new Map<string, PublicCompany[]>()
    for (const c of p.companies.filter(hit)) map.set(c.category, [...(map.get(c.category) ?? []), c])
    return [...map.entries()]
  }, [p.companies, term])
  const convs = p.convs.filter((c) => !term || `${c.title} ${c.company_name}`.toLowerCase().includes(term))

  const fold = (cat: string) => setFolded((s) => { const n = new Set(s); if (n.has(cat)) n.delete(cat); else n.add(cat); return n })

  const remove = async (id: number) => {
    if (!confirm('이 상담 내역을 삭제할까요?')) return
    try { await api.del(`/api/customer/conversations/${id}`); p.onConvsChange(); if (id === p.activeConv) go('/') } catch (e) { toast((e as Error).message, true) }
  }
  const saveEdit = async () => {
    const id = editId, t = editTitle.trim()
    setEditId(null)
    if (id == null || !t) return
    try { await api.patch(`/api/customer/conversations/${id}`, { title: t }); p.onConvsChange() } catch (e) { toast((e as Error).message, true) }
  }

  if (!p.open) {
    return (
      <aside className="side rail">
        <button className="side-toggle" title="사이드바 열기" aria-label="사이드바 열기" onClick={p.onToggle}><PanelIcon /></button>
      </aside>
    )
  }
  return (
    <aside className="side">
      <div className="side-head">
        <button className="new-chat" onClick={() => { p.onNew(); go('/') }}>+ 새 문의</button>
        <span className="spacer" />
        <button className="side-toggle" title="사이드바 닫기" aria-label="사이드바 닫기" onClick={p.onToggle}><PanelIcon /></button>
      </div>
      <label className="side-search">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="업체·대화 검색" aria-label="업체·대화 검색" />
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></svg>
      </label>

      <div className="side-scroll">
        <div className="side-title">업체 선택</div>
        {groups.map(([cat, list]) => (
          <div key={cat} className="tree">
            <button className="tree-cat" aria-expanded={!folded.has(cat) || !!term} onClick={() => fold(cat)}>
              <span className="tri">{folded.has(cat) && !term ? '▷' : '▽'}</span>{cat}
            </button>
            {(!folded.has(cat) || term) && list.map((c) => (
              <button key={c.id} className={`tree-item ${p.activeCompany === c.id ? 'on' : ''}`} title={c.description} onClick={() => go(`/chat/new/${c.id}`)}>
                <span className="muted">ㄴ</span>{c.name}
              </button>
            ))}
          </div>
        ))}
        {!groups.length && <div className="side-empty">{term ? '검색 결과가 없습니다.' : '등록된 업체가 없습니다.'}</div>}

        <div className="side-title mt-24">대화 기록</div>
        {!p.loggedIn && <div className="side-empty">로그인하면 상담 내용이 저장되고 여기에 표시됩니다.</div>}
        {p.loggedIn && !p.isCustomer && <div className="side-empty">고객 계정의 상담 기록만 저장됩니다.</div>}
        {p.isCustomer && convs.map((c) => (
          <div key={c.id} className={`side-conv ${c.id === p.activeConv ? 'on' : ''}`} onClick={() => go(`/chat/${c.id}`)}>
            {editId === c.id ? (
              <input className="input ti-edit" autoFocus value={editTitle} maxLength={50}
                onClick={(e) => e.stopPropagation()} onChange={(e) => setEditTitle(e.target.value)} onBlur={saveEdit}
                onKeyDown={(e) => { if (e.nativeEvent.isComposing) return; if (e.key === 'Enter') saveEdit(); else if (e.key === 'Escape') setEditId(null) }} />
            ) : <>
              <div className="ti">{c.title}</div>
              <span className="conv-actions">
                <button className="icon-btn" title="제목 변경" aria-label="제목 변경" onClick={(e) => { e.stopPropagation(); setEditId(c.id); setEditTitle(c.title) }}><Icon name="edit" size={14} /></button>
                <button className="icon-btn danger" title="삭제" aria-label="삭제" onClick={(e) => { e.stopPropagation(); remove(c.id) }}><Icon name="trash" size={14} /></button>
              </span>
            </>}
            <div className="co">{c.company_name} · {c.updated_at.slice(5, 16)}</div>
          </div>
        ))}
        {p.isCustomer && !convs.length && <div className="side-empty">{term ? '검색 결과가 없습니다.' : '아직 상담 기록이 없습니다.'}</div>}
      </div>
    </aside>
  )
}
