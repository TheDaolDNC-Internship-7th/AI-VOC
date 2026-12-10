// 대문 라우팅 AI의 화면 시안용 대역(stub).
// 실제로는 LLM이 업체 목록을 보고 고르게 될 부분 — 지금은 브라우저에서 키워드로만 판단해 흐름을 보여 준다.
export interface PublicCompany {
  id: number; name: string; category: string; description: string; phone: string
  open_time: string; close_time: string; closed_days: number[]; greeting: string | null; tools: string[]
}

export type RouteResult =
  | { kind: 'connect'; company: PublicCompany }
  | { kind: 'ask'; text: string; choices: PublicCompany[]; category?: string }

// 업종 추정용 단어. 업체 업종(category) 문자열과 키를 맞춘다. 새 업종 업체는 이름·업종명으로는 바로 찾힌다.
const CATEGORY_WORDS: Record<string, string[]> = {
  '가전 AS': ['에어컨', '세탁기', '냉장고', '건조기', '식기세척기', '청소기', 'tv', '티비', '가전', '보일러'],
  '의료': ['치과', '치아', '잇몸', '스케일링', '임플란트', '교정', '충치', '사랑니', '진료'],
  '통신': ['인터넷', '와이파이', 'wifi', '공유기', '랜선', '요금제', '약정', '통신'],
  '의류 쇼핑몰': ['옷', '의류', '사이즈', '반품', '교환', '배송', '주문', '환불', '신발', '쿠폰', '적립금', '바지', '셔츠'],
  '반려동물': ['강아지', '고양이', '반려', '동물병원', '예방접종'],
}

const norm = (s: string) => s.toLowerCase().replace(/\s+/g, '')

function byName(text: string, companies: PublicCompany[]): PublicCompany | undefined {
  const t = norm(text)
  // 업체명 전체, 또는 첫 단어(예: '온누리', '무심사')가 들어 있으면 그 업체
  return companies.find((c) => t.includes(norm(c.name)))
    ?? companies.find((c) => { const head = norm(c.name.split(/\s+/)[0]); return head.length >= 2 && t.includes(head) })
}

function byCategory(text: string, companies: PublicCompany[]): string | undefined {
  const t = norm(text)
  const cats = [...new Set(companies.map((c) => c.category))]
  const direct = cats.find((cat) => t.includes(norm(cat)))
  if (direct) return direct
  let best: string | undefined, score = 0
  for (const cat of cats) {
    const s = (CATEGORY_WORDS[cat] ?? []).filter((w) => t.includes(norm(w))).length
    if (s > score) { best = cat; score = s }
  }
  return best
}

/** 지금까지 사용자가 한 말(history)을 모두 보고 다음 행동을 정한다. */
export function routeTurn(history: string[], companies: PublicCompany[]): RouteResult {
  const latest = history[history.length - 1] ?? ''
  const named = byName(latest, companies) ?? byName(history.join(' '), companies)
  if (named) return { kind: 'connect', company: named }

  const category = byCategory(latest, companies) ?? byCategory(history.join(' '), companies)
  if (category) {
    const choices = companies.filter((c) => c.category === category)
    return { kind: 'ask', category, choices, text: '제품 브랜드(업체)와 모델명을 알려주실 수 있으신가요? 아래에서 바로 고르셔도 됩니다.' }
  }
  return { kind: 'ask', choices: companies, text: '어떤 상품이나 서비스에 대한 문의인지 조금 더 알려주시겠어요? 상담할 업체를 아래에서 고르셔도 됩니다.' }
}
