# DEV_PLAN.md

## Phase 0 — 프로토타입 (방향 설정용)
1. [x] 기준 프로토타입 선정: 팀원 React + FastAPI 프로토타입 (2026-12-08)
2. [x] 비기능 요구사항 확정: React / FastAPI 고정, macOS·Windows 공통 개발 환경
3. [x] 개발 환경 설정 파일 통일 (`.gitattributes`, `.editorconfig`, `.python-version`, `.nvmrc`, `.vscode/`)
4. [x] GitHub 저장소 생성·첫 배포 (https://github.com/TheDaolDNC-Internship-7th/AI-VOC, `dev` 기본 / `main` 배포)
5. [x] 요구사항 정의서·화면 정의서 v0.1 작성 (`docs/refs/`)
6. [x] DB 확정: PostgreSQL + pgvector
7. [x] AI 모델 연결 방식 확정: 각자 PC Ollama, 역할 4개(agent/answer/vision/embedding) 분리, `config.yaml`만으로 교체, 클라우드 GPU 확장 고려, SSE 스트리밍
8. [x] 로컬 DB 구성: `compose.yaml`(PostgreSQL 17 + pgvector + pg_trgm), `.env.example`, README 팀 세팅 가이드
9. [ ] 백엔드·프론트 내부 구조 확정 (ARCHITECTURE "제안" 표: ORM·비동기·라우팅·API 타입 등)
10. [ ] 요구사항 정의서 5장 미결정 사항 결정 + 정의서 개정(IF-27·SCR-10 스트리밍, NFR-10 역할별 모델 설정)
11. [ ] 테스트 환경 구성 (pytest / Vitest) — 두 OS에서 같은 명령으로 실행

## Phase 1 — 본 개발 기반 전환 (진행 중)
기능은 프로토타입에 다 있으므로, 확정한 아키텍처·ERD(260)에 맞게 기반을 바꾸는 순서로 진행한다.
1. [x] 물리 ERD v0.1 작성 (`docs/refs/260`)
2. [x] DB 연결 SQLite → PostgreSQL 전환 (psycopg 3, 스키마 자동 생성, 데모 시드) — 1차
3. [x] DB 연결 안정화: 연결 풀 + 오류 시 롤백, 스키마 정의 `backend/app/schema.sql`로 통일, SQLite 제거 (`dev_lsh`, 2026-12-08)
4. [ ] 스키마를 ERD 260에 맞춤: 타입(TIMESTAMPTZ·JSONB·배열·BOOLEAN), 제약(CHECK·UNIQUE·FK), 마이그레이션 도구로 정의 한 곳에서 관리
5. [ ] RAG를 pgvector로: `VECTOR(1024)` + `embedding_model`, HNSW, `pg_trgm` 키워드 검색을 SQL로
6. [ ] 모델 설정 역할 분리: `config.yaml` `model_servers` + `models.agent/answer/vision/embedding`, `model_usage.role/server`
7. [ ] 인증: `users.email` UNIQUE + `password_hash`, 비밀번호 + JWT (NFR-05)
8. [ ] 지식 등록 백그라운드 처리 (`status: processing → ready/error`)
9. [ ] SSE 답변 스트리밍 (우선순위 낮음)
10. [ ] 테스트 (pytest / Vitest) — Phase 0-11과 같이. pytest 도입·청킹 테스트 6개 (`feat/chunking`)
11. [x] 청킹 개선 + 앞뒤 청크 붙이기 + 검색 평가 세트로 `min_score` 결정 (`feat/chunking`, 2026-12-09)
12. [ ] PDF 텍스트 추출 개선 (PyMuPDF, 스캔 페이지만 OCR) — 라이선스(AGPL) 팀 확인 필요
- 순서·담당은 팀 논의로 확정한다.
