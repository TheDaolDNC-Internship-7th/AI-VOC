# DEVLOG.md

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
