import { useMemo, useState } from 'react'
import { api } from '../../api/client'
import type { User } from '../../api/types'
import { UserAvatar } from '../../components/AccountMenu'
import { Icon, useToast } from '../../components/ui'
import { CompanyAvatar, categoryIcon } from '../../lib/brand'
import { go } from '../../lib/router'
import type { PublicCompany } from '../../lib/routerAgent'

export interface ConvItem { id: number; title: string; company_id: number; company_name: string; updated_at: string; last_message: string }

interface Props {
  open: boolean; onToggle: () => void; companies: PublicCompany[]; convs: ConvItem[]
  user: User | null; onLogin: () => void; activeConv: number | null; activeCompany: number | null
  onConvsChange: () => void; onNew: () => void
}

/** 대화 기록을 '오늘 / 지난 7일 / 이전'으로 묶는다 (updated_at: 'YYYY-MM-DD HH:MM:SS'). */
function groupByDate(convs: ConvItem[]): [string, ConvItem[]][] {
  const today = new Date(); today.setHours(0, 0, 0, 0)
  const weekAgo = new Date(today); weekAgo.setDate(weekAgo.getDate() - 7)
  const out: Record<string, ConvItem[]> = { 오늘: [], '지난 7일': [], 이전: [] }
  for (const c of convs) {
    const d = new Date(c.updated_at.replace(' ', 'T'))
    out[d >= today ? '오늘' : d >= weekAgo ? '지난 7일' : '이전'].push(c)
  }
  return Object.entries(out).filter(([, v]) => v.length)
}

export default function Sidebar(p: Props) {
  const [q, setQ] = useState('')
  const [folded, setFolded] = useState<Set<string>>(new Set())
  const [editId, setEditId] = useState<number | null>(null)
  const [editTitle, setEditTitle] = useState('')
  const toast = useToast()
  const isCustomer = p.user?.role === 'customer'

  const term = q.trim().toLowerCase()
  const groups = useMemo(() => {
    const hit = (c: PublicCompany) => !term || `${c.name} ${c.category} ${c.description}`.toLowerCase().includes(term)
    const map = new Map<string, PublicCompany[]>()
    for (const c of p.companies.filter(hit)) map.set(c.category, [...(map.get(c.category) ?? []), c])
    return [...map.entries()]
  }, [p.companies, term])
  const convs = p.convs.filter((c) => !term || `${c.title} ${c.company_name}`.toLowerCase().includes(term))
  const byCompany = useMemo(() => new Map(p.companies.map((c) => [c.id, c])), [p.companies])

  const fold = (cat: string) => setFolded((s) => { const n = new Set(s); if (n.has(cat)) n.delete(cat); else n.add(cat); return n })
  const newChat = () => { p.onNew(); go('/') }

  const remove = async (id: number) => {
    if (!confirm('이 상담 내역을 삭제할까요?')) return
    try { await api.del(`/api/customer/conversations/${id}`); p.onConvsChange(); if (id === p.activeConv) go('/'); toast('상담 내역을 삭제했습니다.') } catch (e) { toast((e as Error).message, true) }
  }
  const saveEdit = async () => {
    const id = editId, t = editTitle.trim()
    setEditId(null)
    if (id == null || !t) return
    try { await api.patch(`/api/customer/conversations/${id}`, { title: t }); p.onConvsChange() } catch (e) { toast((e as Error).message, true) }
  }

  if (!p.open) {
    return (
      <aside className="side rail" aria-label="사이드바 (접힘)">
        <button className="brand-mark" title="AI VOC 처음으로" aria-label="AI VOC 처음으로" onClick={newChat}><Icon name="sparkles" size={18} /></button>
        <button className="rail-btn" title="사이드바 열기" aria-label="사이드바 열기" onClick={p.onToggle}><Icon name="panel" size={20} /></button>
        <button className="rail-btn" title="새 문의" aria-label="새 문의" onClick={newChat}><Icon name="plus" size={20} /></button>
        <button className="rail-btn" title="업체 찾기" aria-label="업체 찾기" onClick={p.onToggle}><Icon name="search" size={20} /></button>
        <button className="rail-btn" title="대화 기록" aria-label="대화 기록" onClick={p.onToggle}><Icon name="history" size={20} /></button>
      </aside>
    )
  }
  return (
    <aside className="side" aria-label="사이드바">
      <div className="side-head">
        <button className="brand" onClick={newChat} aria-label="AI VOC 처음으로">
          <span className="brand-mark"><Icon name="sparkles" size={16} /></span>AI VOC
        </button>
        <span className="spacer" />
        <button className="icon-btn" title="사이드바 닫기" aria-label="사이드바 닫기" onClick={p.onToggle}><Icon name="panel" size={18} /></button>
      </div>
      <button className="side-new" onClick={newChat}><Icon name="plus" size={16} />새 문의<kbd>대문</kbd></button>
      <label className="side-search">
        <Icon name="search" size={16} />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="업체·대화 검색" aria-label="업체·대화 검색" />
        {q && <button className="icon-btn xs" aria-label="검색어 지우기" onClick={() => setQ('')}><Icon name="x" size={14} /></button>}
      </label>

      <div className="side-scroll">
        <div className="side-title">업체 선택<span className="count">{p.companies.length}</span></div>
        {groups.map(([cat, list]) => {
          const opened = !folded.has(cat) || !!term
          return (
            <div key={cat} className="tree">
              <button className="tree-cat" aria-expanded={opened} onClick={() => fold(cat)}>
                <Icon name={opened ? 'chevronDown' : 'chevronRight'} size={14} />
                <Icon name={categoryIcon(cat)} size={15} />{cat}<span className="count">{list.length}</span>
              </button>
              <div className={`tree-items ${opened ? 'open' : ''}`}>
                {opened && list.map((c) => (
                  <button key={c.id} className={`tree-item ${p.activeCompany === c.id ? 'on' : ''}`} title={c.description} onClick={() => go(`/chat/new/${c.id}`)}>
                    <CompanyAvatar id={c.id} category={c.category} size={22} />{c.name}
                  </button>
                ))}
              </div>
            </div>
          )
        })}
        {!groups.length && <div className="side-empty">{term ? '검색 결과가 없습니다.' : '등록된 업체가 없습니다.'}</div>}

        <div className="side-title mt-16">대화 기록</div>
        {!p.user && (
          <div className="side-cta">
            <Icon name="history" size={18} />
            <span>로그인하면 상담 내용이 저장되고 여기에서 이어서 볼 수 있어요.</span>
            <button className="btn sm" onClick={p.onLogin}>로그인</button>
          </div>
        )}
        {p.user && !isCustomer && <div className="side-empty">고객 계정의 상담만 기록됩니다.</div>}
        {isCustomer && groupByDate(convs).map(([label, list]) => (
          <div key={label}>
            <div className="side-sub">{label}</div>
            {list.map((c) => {
              const co = byCompany.get(c.company_id)
              return (
                <div key={c.id} className={`side-conv ${c.id === p.activeConv ? 'on' : ''}`} onClick={() => go(`/chat/${c.id}`)}>
                  {co ? <CompanyAvatar id={co.id} category={co.category} size={26} /> : <span className="co-avatar" style={{ width: 26, height: 26 }}><Icon name="message" size={13} /></span>}
                  <div className="conv-text">
                    {editId === c.id ? (
                      <input className="input ti-edit" autoFocus value={editTitle} maxLength={50} aria-label="대화 제목"
                        onClick={(e) => e.stopPropagation()} onChange={(e) => setEditTitle(e.target.value)} onBlur={saveEdit}
                        onKeyDown={(e) => { if (e.nativeEvent.isComposing) return; if (e.key === 'Enter') saveEdit(); else if (e.key === 'Escape') setEditId(null) }} />
                    ) : <div className="ti">{c.title}</div>}
                    <div className="co">{c.company_name}</div>
                  </div>
                  {editId !== c.id && (
                    <span className="conv-actions">
                      <button className="icon-btn xs" title="제목 변경" aria-label="제목 변경" onClick={(e) => { e.stopPropagation(); setEditId(c.id); setEditTitle(c.title) }}><Icon name="edit" size={13} /></button>
                      <button className="icon-btn xs danger" title="삭제" aria-label="삭제" onClick={(e) => { e.stopPropagation(); remove(c.id) }}><Icon name="trash" size={13} /></button>
                    </span>
                  )}
                </div>
              )
            })}
          </div>
        ))}
        {isCustomer && !convs.length && <div className="side-empty">{term ? '검색 결과가 없습니다.' : '아직 상담 기록이 없습니다.'}</div>}
      </div>

      {p.user && (
        <div className="side-foot">
          <UserAvatar user={p.user} size={30} />
          <div className="conv-text"><div className="ti">{p.user.name}</div><div className="co">{p.user.company_name ?? p.user.email}</div></div>
        </div>
      )}
    </aside>
  )
}
