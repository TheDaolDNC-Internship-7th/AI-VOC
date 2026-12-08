# DEVLOG.md

## v0.02 (예정) — 2026-12-08
- 원격 저장소 연결: `origin` = https://github.com/TheDaolDNC-Internship-7th/AI-VOC.git
- 브랜치 전략 확정: `dev` = 기본 개발 브랜치, `main` = 배포용.
- 아키텍처 확정: DB는 PostgreSQL, 임베딩 저장·검색은 pgvector.
- 팀 산출물 추가: `docs/refs/` 요구사항 정의서(210), 화면 정의서(230) — 둘 다 v0.1, 프로토타입 기준.
- AI 모델 연결 방식 확정 (ARCHITECTURE "AI 모델 연결")
  - 모델 서버: 각자 PC의 Ollama, OpenAI 호환 API 하나로 통일. `model_servers`에 서버를 추가해 클라우드 GPU(RunPod 등)로 확장
  - 역할 4개 `agent` / `answer` / `vision` / `embedding` 설정 분리. agent·answer가 같으면 1단계, 다르면 answer 모델이 최종 답변 작성
  - 모델 설정은 `config.yaml`만 (관리자 화면은 조회), 비밀값은 `.env`의 변수 이름으로 참조
  - SSE 답변 스트리밍 도입(우선순위 낮음), 관리자 SCR-02는 현재 형태 유지
- 로컬 DB 구성 추가: `compose.yaml`(pgvector/pgvector:pg17), `infra/postgres/init/01-extensions.sql`(vector, pg_trgm), `.env.example`. `.gitignore`에 `!.env.example`
- README를 팀 세팅 가이드로 다시 작성 (OS별 설치 도구, 처음 세팅, 실행, 설정 변경, 브랜치, 자주 나는 문제)
- PRD 비기능 요구사항 4~6 추가, DEV_PLAN 갱신
- 상세: `report/2026-12-08-architecture-decisions.md`

## v0.01 (예정) — 2026-12-08
- 기준 프로토타입 확정: 팀원 React + FastAPI 프로토타입 (`frontend/`, `backend/`, `README.md`, `docs/PROTOTYPE.md`).
  - 앞서 만든 정적 HTML 프로토타입(`prototype/`)과 그 보고서는 폐기·삭제.
- 비기능 요구사항 추가: 프론트엔드 React, 백엔드 FastAPI 필수 / macOS·Windows 공통 개발 환경.
- 개발 환경 통일
  - `.gitattributes`(LF 고정), `.editorconfig`, `.vscode/settings.json`·`extensions.json`
  - `backend/.python-version`(3.12), `.nvmrc`(24), `frontend/package.json` `engines`
  - CRLF로 저장돼 있던 10개 파일을 LF로 변환 (내용 변경 없음)
  - 루트 `.gitignore`: `docs/CLAUDE.md`(비공유), OS 파일(.DS_Store·Thumbs.db), `.env`, 에디터 설정
  - README에 개발 환경 표와 OS별 환경변수 예시 추가
- PRD / ARCHITECTURE / DEV_PLAN을 기준 프로토타입에 맞춰 다시 작성.
- 상세: `report/2026-12-08-baseline-setup.md`
