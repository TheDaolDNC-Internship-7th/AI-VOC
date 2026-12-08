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

## Phase 1 이후 — 팀 리뷰 후 작성
- Phase 0의 9·10번 결과를 받은 뒤 단계를 정한다.
