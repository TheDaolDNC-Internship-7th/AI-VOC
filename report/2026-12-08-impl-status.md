# 2026-12-08 · 1차 구현 현황 점검 + 커밋 규칙 변경

## 체크리스트
- [x] `dev` 최신 커밋 3개 분석 (`456d858`, `6c138e7`, `e4d8cd8`)
- [x] 물리 ERD(260, 17쪽)와 현재 스키마 비교
- [x] PostgreSQL(Docker)에서 백엔드 실행 점검. 사용자 DB(`voc`)는 건드리지 않고 별도 DB `voc_smoke`를 만들어 쓰고 지움
- [x] 프론트엔드 빌드 확인
- [x] 문서 갱신: ARCHITECTURE(현재 코드, ERD 차이, 문제 목록), DEV_PLAN(Phase 1), DEVLOG(날짜 단위로 전환), README
- [x] `.env.example`의 `DATABASE_URL` 형식 문제 수정
- [x] 커밋 규칙 변경: 버전 번호 → Conventional Commits (`docs/CLAUDE.md`, README)
- [x] `.gitignore`에 문서 편집기 잠금 파일 추가

## 요약
- **무엇을**: 팀원 1차 구현의 현재 상태를 실제로 실행해 확인하고, 문서를 현재 코드 기준으로 맞췄다.
- **현재 상태**:
  - 1차 구현은 "프로토타입의 DB 연결을 SQLite에서 PostgreSQL로 바꾼 것"이다. 기능(화면 10개, API 26개, 상담 에이전트)은 프로토타입 그대로 동작한다.
  - ERD 260의 타입·제약·pgvector·인증 컬럼은 아직 반영되지 않았다. 테이블과 컬럼 이름만 같다.
  - AI는 `chat_model` 하나로 판단과 답변을 함께 하고, 기본 모드가 `openai`(Ollama)로 바뀌었다.
- **어떻게 확인했나**:
  - 같은 Docker 컨테이너에 테스트 DB를 따로 만들고, FastAPI TestClient로 관리자·업체·고객 API를 차례로 호출했다.
  - DB 오류 복구는 `db` 모듈을 직접 호출해 확인했다.

## 검증 결과
| 항목 | 결과 |
|---|---|
| 로그인, 관리자 대시보드·로그·CRM, 업체 정보 조회·저장 | 200 정상 |
| 지식 직접 입력 등록 → 청크·임베딩, 검색 테스트 | 정상 (점수 0.687, 키워드 1.0) |
| 고객 상담: 매뉴얼 질문 / 예약 생성 / 내 예약 조회 (fake 모드) | 정상 (예약 #1 생성 후 조회됨) |
| 빈 DB + 옛 SQLite 없음 → 데모 데이터 | 업체·사용자·매뉴얼·30일 사용량 모두 생성 |
| 빈 DB + 옛 SQLite 있음 → 데모 데이터 | 업체·사용자만 생성됨, 매뉴얼·사용량 없음 |
| SQL 오류 1회 뒤 다음 쿼리 | **실패** (`InFailedSqlTransaction`). 백엔드 재시작 전까지 모든 DB 요청 실패 |
| `DATABASE_URL=postgresql+psycopg://…` 환경변수 | **실패** (psycopg가 형식을 거부) → `.env.example` 수정 |
| `npm ci && npm run build` | 통과 |

- 실제 Ollama 모델(openai 모드)로는 돌려 보지 않았다.
- 점검 중 `backend/data/uploads/`(git 제외 폴더)에 테스트 업로드 파일이 생겼다. `backend/data/voc.db`는 잠시 이름을 바꿨다가 원래대로 돌려놓았다.

## 남은 이슈
- DB 연결 안정화(롤백·연결 풀)를 가장 먼저 처리해야 한다 → DEV_PLAN Phase 1-3.
- ERD 반영, pgvector 전환, 모델 역할 분리, 인증 → DEV_PLAN Phase 1-4~7.
- ERD 260에 `knowledge_docs.stored_path`가 없다. 업로드 파일 경로로 필요하므로 ERD에 추가해야 한다.
- 커밋 이력: 문서 편집기 잠금 파일(`~$260…pptx`, `.~lock.260…pptx#`)이 커밋됐다가 다음 커밋에서 지워졌다.
  - 다른 프로젝트 파일로 보이는 `260.PDF Brief AI 시스템 물리 ERD 다이어그램.pptx`(6MB)도 루트에 커밋됐다가 지워졌지만, 저장소 이력에는 남아 있다.
  - 재발 방지로 `.gitignore`에 `~$*`, `.~lock.*#`를 추가했다.
