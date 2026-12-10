// 공개 업체 정보를 대문 라우팅 AI의 화면과 결과 타입에 사용한다.
export interface PublicCompany {
  id: number; name: string; category: string; description: string; phone: string
  open_time: string; close_time: string; closed_days: number[]; greeting: string | null; tools: string[]
}

export type RouteResult =
  | { kind: 'connect'; company: PublicCompany }
  | { kind: 'ask'; text: string; choices: PublicCompany[]; category?: string }
