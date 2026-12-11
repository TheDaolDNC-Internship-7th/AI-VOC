# DEV_PLAN.md

## Phase 0 — 프로토타입 (방향 설정용)
1. [x] 기준 프로토타입 선정: 팀원 React + FastAPI 프로토타입 (2026-12-08)
2. [x] 비기능 요구사항 확정: React / FastAPI 고정, macOS·Windows 공통 개발 환경
3. [x] 개발 환경 설정 파일 통일 (`.gitattributes`, `.editorconfig`, `.python-version`, `.nvmrc`, `.vscode/`)
4. [x] GitHub 저장소 생성·첫 배포 (https://github.com/TheDaolDNC-Internship-7th/AI-VOC, `dev` 기본 / `main` 배포)
5. [x] 요구사항 정의서·화면 정의서 v0.1 작성 (`deliverables/200_분석설계/`)
6. [x] DB 확정: PostgreSQL + pgvector
7. [x] AI 모델 연결 방식 확정: 각자 PC Ollama, 역할 4개(agent/answer/vision/embedding) 분리, `config.yaml`만으로 교체, 클라우드 GPU 확장 고려, SSE 스트리밍
8. [x] 로컬 DB 구성: `compose.yaml`(PostgreSQL 17 + pgvector + pg_trgm), `.env.example`, README 팀 세팅 가이드
9. [ ] 백엔드·프론트 내부 구조 확정 (ARCHITECTURE "제안" 표: ORM·비동기·라우팅·API 타입 등)
10. [ ] 요구사항 정의서 5장 미결정 사항 결정 + 정의서 개정(IF-27·SCR-10 스트리밍, NFR-10 역할별 모델 설정)
11. [ ] 테스트 환경 구성 (pytest / Vitest) — 두 OS에서 같은 명령으로 실행. pytest는 도입됨 (`uv run pytest`)

## Phase 1 — 본 개발 기반 전환 (진행 중)
기능은 프로토타입에 다 있으므로, 확정한 아키텍처·ERD(260)에 맞게 기반을 바꾸는 순서로 진행한다.
1. [x] 물리 ERD v0.1 작성 (`deliverables/200_분석설계/260_ERD/`)
2. [x] DB 연결 SQLite → PostgreSQL 전환 (psycopg 3, 스키마 자동 생성, 데모 시드) — 1차
3. [x] DB 연결 안정화: 연결 풀 + 오류 시 롤백, 스키마 정의 `backend/app/schema.sql`로 통일, SQLite 제거 (`dev_lsh`, 2026-12-08)
4. [ ] 스키마를 ERD 260에 맞춤: 타입(TIMESTAMPTZ·JSONB·배열·BOOLEAN), 제약(CHECK·UNIQUE·FK), 마이그레이션 도구로 정의 한 곳에서 관리
5. [ ] RAG를 pgvector로: `VECTOR(1024)` + `embedding_model`, HNSW, `pg_trgm` 키워드 검색을 SQL로 — 진행 중: `embedding_vector vector(1024)` 저장·코사인 후보 검색 적용(`jh`, 2026-12-09). 남음: HNSW, `embedding_model`, 컬럼 이름 ERD와 맞춤, 키워드 검색 SQL
6. [ ] 모델 설정 역할 분리: `config.yaml` `model_servers` + `models.agent/answer/vision/embedding`, `model_usage.role/server`
7. [ ] 인증: `users.email` UNIQUE + `password_hash`, 비밀번호 + JWT (NFR-05)
8. [x] 지식 등록 백그라운드 처리 (`status: processing → ready/error`), 임베딩 묶음 요청 (`dev_kims`, 2026-12-09)
9. [ ] SSE 답변 스트리밍 (우선순위 낮음)
10. [ ] 테스트 (pytest / Vitest) — Phase 0-11과 같이. pytest 도입·청킹 테스트 6개 (`feat/chunking`)
11. [x] 청킹 개선 + 앞뒤 청크 붙이기 + 검색 평가 세트로 `min_score` 결정 (`feat/chunking`, 2026-12-09)
12. [x] PDF 추출 개선: PyMuPDF + 텍스트가 없거나 깨진 페이지만 OCR(RapidOCR), 표·그림 청크, HWP/HWPX (`jh`, 2026-12-09). PyMuPDF 라이선스(AGPL) 팀 확인 필요
13. [x] 병합 후 정리: 스캔본 지원 확정에 맞춰 README·등록 화면 문구, README 산출물 링크·테스트 안내, 중복 ERD 파일 (2026-12-09)
15. [x] 스캔 PDF OCR 품질: 글자 방향 분류기 끄기로 줄 누락 해결 (2026-12-09)
16. [ ] 스캔 PDF 남은 과제: 거꾸로·기울어진 스캔 페이지 처리, 글자 오인식 대응, 스캔 이미지(PNG·JPG) 업로드도 OCR할지 결정
17. [x] 느린 PC 대응: 업체 지식 내보내기·가져오기(`app.kb_export`/`app.kb_import`), PDF 그림 설명 끄기(`pdf_images.caption`) (2026-12-09)
14. [ ] 실제 업체 매뉴얼(PDF)로 등록 시간·검색 품질 확인, 평가 질문 세트 확대, 매뉴얼에 없는 질문을 LLM이 거절하는지 대화로 확인
18. [x] 비전 모델(RunPod Qwen) 기반 지식 등록: 페이지 → 마크다운 → 제목 정리 → 제목 기준 청킹. 실험(BN81) 후 운영 연결 — 글자 PDF는 'Qwen + PDF 글자 참고', 스캔 쪽은 'Qwen + OCR 대조 의심 단어 → 지식 화면에서 사람 검토'. RunPod 프로필에서만 (`feat/vlm-ingest` 브랜치, `report/2026-12-11-vlm-ingest.md`). 남은 것: 실제 스캔 매뉴얼 전체 재확인, 답변 품질 비교(연기), kb_export에 검토 결과 파일 포함
18-2. [x] 지식 검토 중간 저장·이어서, 표 머리글 제외 (`report/2026-12-11-review-draft.md`)
18-1. [x] 등록 실패 문서 '다시 색인' 버튼 (비전 모델 결과 재사용, `report/2026-12-11-reindex-button.md`)
- 순서·담당은 팀 논의로 확정한다.
