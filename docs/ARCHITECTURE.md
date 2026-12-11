# ARCHITECTURE.md

## 기술 스펙

### 확정
| 항목 | 결정 | 근거·일자 |
|---|---|---|
| 프론트엔드 | **React** (TypeScript + Vite) | 비기능 요구사항, 변경 불가 |
| 백엔드 | **FastAPI** (Python 3.12 + uv) | 비기능 요구사항, 변경 불가 |
| DB | **PostgreSQL 17**, 임베딩 저장·검색은 **pgvector** | 2026-12-08 |
| 로컬 DB 실행 | Docker Compose (`compose.yaml`, `pgvector/pgvector:pg17`) | 2026-12-08 |
| 모델 서버 | 각자 PC의 **Ollama** (OpenAI 호환 API). 팀 RunPod은 `.env` `VOC_MODEL_PROFILE=runpod`으로 전환 (2026-12-11) | 2026-12-08 |
| 모델 역할 | `agent`(판단·도구 선택) / `answer`(답변 작성) / `vision` / `embedding` 4개를 설정에서 분리. agent·answer는 같은 모델일 수도, 다른 모델일 수도 있음 | 2026-12-08 |
| 모델 설정 위치 | **`config.yaml`만** (관리자 화면은 조회만, DB에 저장하지 않음) | 2026-12-08 |
| 답변 스트리밍 | 넣는다 (SSE) — 우선순위 낮음 | 2026-12-08 |
| 관리자 "사용 모델 현황" | 화면 정의서 SCR-02 현재 상태(사용량 그래프 + 사용 중 모델 목록) 유지 | 2026-12-08 |
| 브랜치 | `dev` 기본 개발, `main` 배포. 작업 브랜치는 `dev`에서 따서 `dev`로 병합 | 2026-12-08 |
| 기준 문서 | `deliverables/200_분석설계/` 요구사항 정의서 210(FR/NFR/IF 번호), 화면 정의서 230(SCR/MSG 번호), **물리 ERD 260**(테이블·컬럼·인덱스) | 각 v0.1 |
| 커밋 규칙 | 기능 단위, Conventional Commits `type(scope): 요약`, 버전 번호 없음 | 2026-12-08 |

### 현재 코드 (2026-12-09 · `dev` `176d11b` — PR #3 백그라운드 등록, #4 청킹·평가, #5 PDF 추출·pgvector 병합 후)
| 항목 | 내용 |
|---|---|
| 프론트엔드 | React 19 + TypeScript + Vite (`frontend/`, 포트 3000, `/api` → 8000 프록시). 차트는 SVG. **화면 구조 (2026-12-10 와이어프레임)**: 대문 `#/`(`pages/portal/`: 라우팅 AI 채팅·접이식 사이드바·계정 메뉴) → 업체 상담 `#/chat/new/{업체}`·`#/chat/{대화}` → 관리 `#/manage/company/*`·`#/manage/admin/*`(`pages/manage/ManageShell`, 상단 탭). 로그인은 모달. 라우팅 AI는 `lib/routerAgent.ts` 키워드 대역(시안). 비로그인 업체 목록은 `GET /api/public/companies`(상담 시간·휴무일 포함). 업체 '종합 테스트'는 `POST /api/company/test-chat`(form: text·history JSON·image): 저장된 업체 설정으로 `agent.respond(..., history=)`를 부르고 대화를 저장하지 않는다(이전 대화는 화면이 매번 보냄, 첨부 이미지는 응답 후 삭제, 감사 로그 `chat.test`만 남김). 디자인 토큰·애니메이션은 `src/index.css`, 아이콘·스위치·모달은 `components/ui.tsx` |
| 백엔드 | FastAPI + uvicorn (`backend/`, 포트 8000). API 26개 (IF-01~27 대응), 동기 방식, SQL 직접 작성 |
| DB 연결 | **PostgreSQL** (psycopg 3 + `psycopg_pool` 연결 풀, 1~10개). `backend/app/db.py` — 함수 호출마다 연결을 빌려 쓰고 성공이면 commit, 예외면 rollback. `?` → `%s` 변환으로 프로토타입 SQL 재사용 |
| 스키마 | 테이블 9개. **정의는 `backend/app/schema.sql` 한 곳**. 백엔드 시작 때 `db.init()`이 실행(`IF NOT EXISTS`, 여러 번 실행해도 안전). 확장(vector, pg_trgm)도 이 파일이 설치해 기존 볼륨에도 적용. `knowledge_chunks`에 `chunk_type`(text/table/image)·`embedding_vector vector(1024)`를 `ADD COLUMN IF NOT EXISTS`로 추가하고, `meta`가 TEXT면 시작 때 JSONB로 바꾼다. 옛 `embedding TEXT` 컬럼은 남아 있지만 쓰지 않음. 마이그레이션 도구 없음 |
| 시드 | 수동 실행 전용(`uv run python -m app.seed`). 사용자가 0명인 빈 DB에만 데모 업체·사용자·30일 사용량을 만든다. 백엔드 시작 때는 실행하지 않으므로 지우거나 바꾼 데이터가 되살아나지 않는다 (2026-12-10) |
| DB 접속 정보 | `config.database_url()`: 환경변수 `DATABASE_URL` → 루트 `.env`의 `DATABASE_URL` → `POSTGRES_*`로 조합. `postgresql+psycopg://` 형식도 받음. DB가 안 떠 있으면 시작 때 안내 메시지와 함께 실패 |
| AI | `config.yaml` `ai.mode: openai`(**기본 = Ollama**, `qwen3.5:4b`) / `fake`(모델 없이 확인용). `chat_model` 하나가 판단+답변 — 역할 분리 전 |
| 임베딩 | `embedding.mode: openai`(기본 = Ollama `bge-m3`, 1024차원) / `hash`(모델 없이 확인용, 같은 1024차원). `batch_size`(32)개씩 나눠 요청. 차원이 `embedding.dim`과 다르면 등록 실패. 기존 문서 재색인: `cd backend && uv run python -m app.reindex` |
| 검색 | **pgvector** 코사인 거리로 같은 업체·`ready` 문서의 후보 `max(top_k×5, 20)`개를 SQL에서 뽑고, 파이썬에서 0.5 × 코사인 + 0.5 × 키워드(글자 2-gram·영숫자 코드)로 다시 정렬. 벡터 인덱스(HNSW)·`pg_trgm` 키워드 검색은 아직 없음 |
| 지식 추출 (`services/extractors/`) | TXT·MD: UTF-8/CP949/EUC-KR 순으로 읽음. **PDF: PyMuPDF** — 글자 크기로 제목을 `##`로 표시, 표는 `열: 값` 형식의 표 청크, 100×80px 이상 그림은 잘라 저장하고 비전 모델 설명을 붙여 이미지 청크. 텍스트가 없거나 깨진 페이지만 **RapidOCR**(PP-OCRv5 한국어, 로컬 CPU 한 쪽 1~2초 / runpod 프로필은 Pod GPU의 `POST /v1/ocr`, 2026-12-11)로 OCR — **스캔본 지원은 필수 요구** (2026-12-09 확정). 글자 방향 분류기는 끔. OCR 모델(약 18MB)은 첫 OCR 때 `.venv`로 자동 다운로드 (`config.yaml` `pdf_ocr`). **HWP·HWPX**: LibreOffice로 PDF 변환 후 같은 처리. 이미지: 업체가 쓴 설명·태그(+자동 설명) 한 청크 |
| 지식 추출 — 비전 모델 (`extractors/vlm.py`, 2026-12-11) | **runpod 프로필의 PDF·HWP**(`pdf_vlm.enabled: auto`). 쪽 PNG(150dpi)를 Qwen에 4쪽씩 동시에 보내 마크다운으로 받음. 믿을 수 있는 PDF 글자가 있는 쪽은 글자 데이터를 함께 줘 원문 표현을 그대로 쓰게 함. 보호 장치: 잘림·같은 줄 15회 반복·한자/가나 섞임이면 온도 0.3으로 한 번 더, 그래도 실패하면 그 쪽만 PDF 글자/OCR로 대체. 스캔 쪽은 OCR(Pod)과 대조해 OCR에 없는 단어를 검토 목록으로 저장(자동 수정은 하지 않음 — 실험에서 Qwen 자가 수정은 틀린 수정이 섞임). 모든 쪽을 옮긴 뒤 앞 4쪽(목차) 기준으로 제목 단계를 한 번에 맞춤. 청크: 제목 경로(`장 > 절 > 항`)를 section으로, 글 블록은 `chunk_text`, 표는 머리글 행을 반복하며 자름. 결과는 `kb/{업체}/extracted/{문서}_vlm.json`(쪽별 마크다운·검토 단어)과 쪽 PNG(110dpi, 모든 쪽)로 저장 → 재색인·검토 반영 때 비전 모델을 다시 부르지 않음. 그림: 하나씩 잘라 내지 않고 `[그림: …]`이 든 청크의 `meta.image`에 그 쪽 PNG를 붙임(상담 근거 `image_url`로 보임, 벡터 그림·스캔본도 동일). 재색인 때 새 청크가 더 쓰지 않는 그림 파일은 지움. 로컬 프로필은 아래 PyMuPDF 경로 그대로 |
| 지식 다시 색인 API | `POST /api/company/knowledge/{id}/reindex` — 등록 실패(임베딩 서버 일시 오류 등) 문서를 올린 원본 그대로 다시 처리(백그라운드, `_ingest_job`). 비전 모델 결과 JSON이 있으면 재사용해 Qwen 재호출 없이 청크·임베딩만 새로 만듦. 처리 중이면 409, 원본 파일이 없으면 400. 지식 화면에서 오류 상태 문서에 '다시 색인' 버튼 |
| 지식 검토 API | `GET /api/company/knowledge/{id}/review` 검토 단어(쪽·단어·OCR 근접 단어·문장·쪽 이미지), `POST …/review` `{decisions:[{page, word, fix}]}` — fix가 있으면 그 쪽 마크다운에서 바꾸고 다시 색인(백그라운드), 비어 있으면 '맞음'. `PUT …/review/draft` `{items:[{page, word, fix, seen}]}` — 중간 저장(결과 JSON의 검토 단어에 `draft`·`seen`만 기록, 본문·청크는 그대로), GET이 함께 돌려줘 이어서 검토. 화면은 본 쪽만 반영하고 나머지는 남김. 표 머리글 줄(바로 아래가 `|---|`)과 그림 설명 속 단어는 대조하지 않음 — 예전 결과도 목록을 꺼낼 때 걸러 내고 `review_count`를 다시 맞춤. 설명 문장은 마크다운 기호를 지우고 단어 앞뒤 50자. `knowledge_docs.review_count`(남은 검토 수)·`progress`(처리 진행 표시) 컬럼 추가 |
| 지식 등록 처리 | 업로드는 파일 저장·문서 행 생성 후 바로 응답(`status: processing`), 추출·청킹·임베딩은 FastAPI BackgroundTasks. 끝나면 `ready`/`error`. 화면은 처리 중 문서가 있으면 3초마다 목록을 다시 읽음. 서버 재시작으로 중단된 문서는 시작 때 `error`로 표시. 이미지 청크는 화면에서 메모·태그를 고치면 다시 임베딩. PDF 그림 설명은 `pdf_images.caption`으로 끌 수 있음. 문서 삭제 때 원본과 PDF에서 잘라낸 그림 파일을 함께 지움 |
| 지식 주고받기 (`app/kb_export.py`, `app/kb_import.py`) | `--all`(모든 업체) 또는 `--company`(하나)의 업체 설정·업체 담당자 계정·등록 완료 문서·청크(임베딩 포함)·업로드 파일(원본·그림·쪽 이미지·비전 모델 결과 JSON)을 zip(manifest.json 형식 2 + files/)으로 내보내고 가져옴. 업체는 이름으로 찾고, 없으면 설정 그대로 만들고 담당자 계정도(같은 이메일 없으면) 만듦. 문서·청크 id와 파일 경로는 새로 만들고, 비전 모델 결과 JSON 안 쪽 이미지 경로도 바꿈. 임베딩 mode·model·dim이 다르면 거부. 같은 제목 문서는 건너뜀, `--replace`면 문서를 바꾸고 기존 업체 설정도 덮어씀. 형식 1(예전 업체 하나 zip)도 읽음. 대화·예약·고객 계정·로그는 대상 아님 |
| 청킹 | 문장 단위로 `chunk_chars`(1400자)까지 묶음(문장을 자르지 않음, 넘는 한 문장만 강제 분할). 겹침 `chunk_overlap`(140자)도 문장 단위. 마크다운 제목은 청크 경계. 청크 앞에 `문서 제목 (p.쪽) > 소제목` 줄을 붙여 임베딩 |
| 근거 확장 | 상위 `top_k`(3)개 중 `min_score`(0.25) 이상인 청크마다 같은 문서의 앞뒤 `neighbor_window`(1)개 청크를 붙여 LLM에 전달. 겹치는 범위는 한 덩어리로 합치고 반복되는 제목·겹침 문장은 지움 |
| 검색 평가 | `backend/evals/` — 질문 45개(답 있음 36 · 답 없음 9)로 정답 청크 순위와 `min_score`별 정답 수를 측정. 병합 후(pgvector, 1400자): 정답 청크 1등 33개·상위 3 안 36개, `min_score` 0.25에서 41/45. pytest 6개(`backend/tests/`). 실행: `cd backend && uv run python -m evals.run_rag` (상세 `backend/evals/README.md`) |
| 상세 | `docs/PROTOTYPE.md` (프로토타입 설계 메모) |

### ERD(260) 대비 구현 차이
테이블 이름은 ERD와 같지만, 타입·제약·인덱스는 대부분 아직 프로토타입 그대로다. (2026-12-09 기준)

| 구분 | ERD 260 | 현재 구현 |
|---|---|---|
| 타입 | `TIMESTAMPTZ`, `TIME`, `JSONB`, `TEXT[]`, `SMALLINT[]`, `BOOLEAN`, `VARCHAR(n)` | `knowledge_chunks.meta`만 JSONB. 나머지는 `TEXT`/`INTEGER` (일시는 문자열, JSON은 문자열, `ok`는 0/1) |
| 임베딩 | `knowledge_chunks.embedding VECTOR(1024)` + `embedding_model`, HNSW(코사인) | `embedding_vector vector(1024)` (이름이 다름, 옛 `embedding TEXT`도 남음), `embedding_model` 없음, HNSW 없음 |
| 키워드 검색 | `companies.name`·`knowledge_chunks.text`에 `pg_trgm` GIN 인덱스 | 없음 (파이썬 계산) |
| 인증 컬럼 | `users.email` UNIQUE, `users.password_hash` | 둘 다 없음 (데모 계정 선택) |
| 모델 사용량 | `model_usage.role`(agent/answer/vision/embedding) + `server` | `kind`(chat/vision/embedding), `server` 없음 |
| 제약 | CHECK(상태·역할 값, `close_time > open_time` 등), `UNIQUE(doc_id, seq)` | 없음 |
| 관계 | `bookings.conversation_id` → SET NULL FK, `knowledge_chunks.company_id` FK, RESTRICT 규칙 | 두 FK 없음, 나머지는 기본(NO ACTION)·CASCADE |
| 기타 | `companies.updated_at`, `knowledge_docs.status` 기본 `processing` | `updated_at` 없음, 기본 `ready` |
| ERD에 없는 컬럼 | — | `knowledge_docs.stored_path`(업로드 파일 경로), `knowledge_chunks.chunk_type`(text/table/image) — 둘 다 필요함 → ERD에 추가 필요 |

### 1차 구현에서 확인된 문제 (2026-12-08 점검 → `dev_lsh`에서 처리)
| 문제 | 처리 |
|---|---|
| SQL 오류 1회 후 모든 DB 요청 실패 (전역 연결, 롤백 없음) | ✅ 연결 풀 + 요청 단위 commit/rollback으로 해결 |
| 스키마 정의가 두 곳 (`db.py` `SCHEMA`, `infra/.../02-ai-voc-schema.sql`) | ✅ `backend/app/schema.sql` 하나로 통일, init SQL은 확장만 |
| 옛 SQLite가 있으면 데모 데이터 일부만 생성 | ✅ SQLite 이관 코드·`storage.db_path` 설정·로컬 `voc.db` 삭제. SQLite는 더 이상 쓰지 않음 |
| AI 기본값 | ✅ 기본은 Ollama(`openai`)로 확정. `config.yaml` 주석 정리 |
| `DATABASE_URL` 형식 (`postgresql+psycopg://` 거부) | ✅ 두 형식 모두 받음, `.env`의 `DATABASE_URL`도 읽음 |
| 동시 처리 (연결 1개 + 락) | ✅ 연결 풀(최대 10개) |
| 마이그레이션 도구 없음 | 남음 → DEV_PLAN Phase 1-4 (ERD 반영 때 함께) |

### 2026-12-09 병합 후 확인된 문제
| 문제 | 상태 |
|---|---|
| `dev ← jh` 충돌을 "둘 다 허용"으로 합쳐 `rag.py`에 `chunk_text`·`search`가 두 벌, `config.yaml`에 `embedding.dim`이 두 번(1024/512), `uv.lock` 문법 깨짐 → 매뉴얼 검색 시 오류, `uv sync` 실패 | ✅ `8ec6bb9`, `176d11b`에서 정리 |
| 스캔 PDF 안내가 코드와 다름: README·지식 등록 화면은 "스캔본 지원 안 함"인데, 코드는 텍스트가 없거나 깨진 페이지를 OCR함 | ✅ 스캔본 지원으로 확정, README·화면 문구 수정 |
| OCR이 줄을 통째로 빠뜨림: RapidOCR 글자 방향 분류기가 정상 가로줄을 뒤집힌 글자로 판단 → 엉터리 인식 → 점수 미달로 버려짐. 평가용 스캔 매뉴얼 원문 유사도 0.82, 50줄 중 11줄 누락 | ✅ 방향 분류기 끔 → 유사도 0.995. 대신 거꾸로 스캔된 페이지는 못 읽음 (남음) |
| OCR 글자 오인식 (밸브→벨브, 꽂으면→꽃으면) | 남음 — 검색은 대부분 됨(스캔본 평가 39/45, 텍스트본 41/45). 사전 보정·더 큰 모델은 실제 매뉴얼로 판단 |
| 산출물이 `docs/refs/` → `deliverables/`로 옮겨졌는데 README·PRD 링크가 옛 경로. ERD pptx가 `230_화면정의/`에도 한 부 더 있음 | ✅ 경로 수정, 중복 pptx(같은 파일) 삭제 |
| 벡터 인덱스(HNSW) 없음: 업체 문서가 많아지면 매 검색이 전체 순차 비교 | 남음 → Phase 1-5 |
| PDF 안의 그림마다 등록 중에 비전 모델 호출 → CPU에서 그림이 많은 PDF는 등록이 오래 걸림. 실패하면 설명 없이 등록 | 남음 — 실제 매뉴얼로 시간 측정 필요 |
| macOS에서 올린 한글 파일명은 NFD(자모 분리형)로 저장 → PDF 한국어 판별 실패. 깨진 글자 속 옛한글 자모를 한글로 세어 일부 페이지가 OCR 없이 깨진 채 등록됨 (나비엔 스마트톡 설명서 13/24쪽) | ✅ 업로드 때 NFC로 맞춤, 깨짐 판별을 제목과 무관하게 바꿈 |
| PyMuPDF는 AGPL 라이선스 | 남음 — 팀 확인 필요 |
| 매뉴얼에 없는 같은 업종 질문은 검색 점수로 못 거름 (평가 세트) | 남음 — LLM 프롬프트 규칙으로 처리, 대화로 확인 필요 |

### 제안 (팀 확인 후 확정)
| 항목 | 제안 |
|---|---|
| ORM·마이그레이션 | SQLAlchemy 2.0 + Alembic, 드라이버 psycopg 3, `pgvector` 파이썬 패키지 |
| 비동기 | 모델 호출이 길어서(CPU 15~40초) async 엔드포인트 + `httpx.AsyncClient` |
| 키워드 검색 | `pg_trgm` (PostgreSQL 기본 전문 검색은 한국어 형태소 분석이 안 됨) |
| 지식 등록 처리 | ✅ 1차 적용: FastAPI BackgroundTasks + 문서 상태(처리 중/완료/오류). 부하가 커지면 작업 큐 |
| 프론트 라우팅·데이터 | react-router, TanStack Query |
| API 타입 공유 | FastAPI OpenAPI → `openapi-typescript`로 TS 타입 생성 |
| 인증 | 비밀번호 + JWT (NFR-05) |

## 시스템 구성 (본 개발 목표)
```
[브라우저] React (Vite :3000)
     │  /api (JSON, 파일은 multipart, 답변 스트림은 SSE)
     ▼
[FastAPI :8000] ─ routers ─ services ─ repositories ──▶ [PostgreSQL 17 + pgvector]  ← Docker (compose.yaml)
     │                        │
     │                        └─ agent (도구 루프) ─ tools: search_manual · analyze_image ·
     │                                                     check_available_slots · create_booking · list_my_bookings
     ▼
 모델 게이트웨이 (역할 → 모델 서버 → 모델)  ── OpenAI 호환 HTTP ──▶ Ollama (각자 PC :11434)
                                                                 └▶ 팀 RunPod (VOC_MODEL_PROFILE=runpod)
```

## AI 모델 연결

### 원칙
1. **통신 방식은 OpenAI 호환 API 하나.** Ollama, llama.cpp `llama-server`, vLLM, RunPod(vLLM 워커)가 모두 `/v1/chat/completions`, `/v1/embeddings`를 지원한다. 모델 서버를 바꿔도 코드는 그대로다.
2. **역할과 서버를 분리한다.** `config.yaml`에 모델 서버(어디에) 목록과 역할별 모델(무엇을)을 따로 둔다. 역할마다 다른 서버를 가리킬 수 있다. 예: 답변만 클라우드 GPU, 임베딩은 로컬.
3. **비밀값은 `.env`에만 둔다.** `config.yaml`에는 환경변수 이름(`api_key_env`)만 적는다 (NFR-07).
4. **설정 변경은 `config.yaml` 수정 후 백엔드 재시작.** 관리자 화면(SCR-02)은 현재 설정을 보여주기만 한다.
5. **가짜 AI 모드는 유지한다.** 모델 없이도 화면·흐름을 확인할 수 있게 한다 (NFR-10).

### `config.yaml` 목표 구조 (본 개발)
```yaml
model_servers:                     # "어디에" — 이름을 붙여 두고 역할에서 참조
  local:                           # 각자 PC의 Ollama
    base_url: http://127.0.0.1:11434/v1
    api_key_env: null              # 키 없음
    timeout_s: 120
  # runpod:                        # (추후) 클라우드 GPU — 주소 형식은 서비스에 맞게
  #   base_url: https://<runpod-endpoint>/v1
  #   api_key_env: RUNPOD_API_KEY  # .env 의 변수 이름
  #   timeout_s: 60

models:                            # "무엇을" — 역할별 모델
  agent:                           # 질문 판단, 도구 선택 (tool calling 지원 모델 필수)
    server: local
    model: qwen3.5:4b
    temperature: 0.1
    max_tool_rounds: 3             # FR-17
  answer:                          # 도구 결과를 근거로 답변 작성 (스트리밍)
    server: local
    model: qwen3.5:4b
    temperature: 0.3
    stream: true
  vision:                          # 고객 사진 설명, 매뉴얼 이미지 설명 자동 생성
    server: local
    model: qwen3.5:4b
  embedding:                       # 청크·질문 벡터
    server: local
    model: bge-m3
    dim: 1024                      # pgvector 컬럼 차원과 같아야 함

fake_mode: false                   # true면 모든 역할을 규칙 기반 가짜 모델로 (환경변수 VOC_FAKE_AI 우선)
```
- 프로토타입의 `ai.chat_model` → `models.agent` + `models.answer`, `ai.vision_model` → `models.vision`, `embedding` → `models.embedding`으로 옮긴다.
- 서버별 추가 요청 필드(예: Ollama thinking 끄기 `reasoning_effort: none`)는 `model_servers.<이름>.extra_body`나 역할별 `extra_body`로 둔다.

### agent와 answer가 같을 때 / 다를 때
| 경우 | 동작 | 모델 호출 수 (도구 1회 기준) |
|---|---|---|
| 같은 서버·같은 모델 | agent 루프의 마지막 응답(도구 호출 없이 나온 답)을 그대로 답변으로 쓴다 — 프로토타입 방식 | 2회 |
| 다른 모델 | agent는 도구 선택·실행만 하고 "답변 준비 완료"로 끝낸다. answer 모델이 업체 프롬프트 + 도구 결과로 답변을 쓴다 | 2회 + 답변 1회 |
- 같은지 여부는 설정의 `server`+`model`로 판단한다. 코드 경로는 하나이고, 마지막 단계만 갈린다.
- 다르게 쓰는 대표적인 경우: agent를 작은 로컬 모델로 두고, answer만 클라우드 GPU의 큰 모델로 둔다 (말투·문장 품질 개선).

### 클라우드 GPU 확장 (RunPod 등)
- **현재 구현 (2026-12-11): 개인 `.env`의 모델 프로필.** `VOC_MODEL_PROFILE=local|runpod`. `runpod`이면 `config.py`가 `ai.base_url`·`api_key`·`chat_model`·`vision_model`을 `RUNPOD_*` 값으로 바꾸고 임베딩도 같은 서버로 보낸다(모델명은 `config.yaml`의 `bge-m3` 그대로 → 로컬과 오가도 재색인 없음). 필수 값(`RUNPOD_BASE_URL`·`RUNPOD_API_KEY`·`RUNPOD_CHAT_MODEL`)이 비면 시작 시 오류. 주소·토큰은 팀원마다 `.env`에만 둔다. 사용법: 루트 `RUNPOD.md`.
- **OCR도 Pod에서 (2026-12-11):** runpod 프로필이면 `extractors/ocr.py`가 OCR할 페이지 PNG를 `{RUNPOD_BASE_URL}/ocr`에 같은 토큰으로 보낸다. 응답 `{"lines": [[글자, 점수, 상자 좌표], …]}`를 로컬 결과와 같은 규칙(점수 0.25 미만 제외, 표·그림 영역 제외, 위→아래 정렬)으로 합친다. 엔진 설정(PP-OCRv5, 방향 분류기 끔)은 `extractors/ppocr.py` 하나를 로컬과 Pod가 같이 쓴다.
  - Pod 구성: `infra/runpod/ocr_server.py`(+`ppocr.py`)를 `/workspace/voc/`에 두고 127.0.0.1:8001로 띄운다. 외부 포트는 열지 않고 기존 8000번 게이트웨이가 인증한 `/v1/ocr`만 넘긴다. 검출·인식 모델이 모두 CUDA일 때만 시작(onnxruntime-gpu). **게이트웨이·`start.sh`·`start-ocr.sh`는 Pod에만 있고 저장소에는 없다** (남은 과제).
  - PDF 추출은 쪽마다 OCR·비전 호출 시간을 로그로 남긴다(`PDF doc= page= profile= ocr_s= vision_s= total_s=`).
- runpod 프로필도 `config.yaml`의 `ai.extra_body`(`reasoning_effort: none`, 생각 끄기)를 그대로 쓴다 — Pod도 Ollama. 처음엔 빈 값으로 덮어써 상담 호출이 생각 모드로 돌았음 (2026-12-11 수정).
- runpod 프로필에서는 LLM 오류 시 규칙 기반 대체(`_fake_plan`)를 하지 않고 503으로 알린다(고객·비회원·종합 테스트 동일). 고객 상담은 방금 저장한 질문·첨부·제목을 되돌려, 답 없는 질문이 다음 문맥에 섞이지 않게 한다. local 프로필은 기존처럼 규칙 기반으로 대체.
- 아래 `model_servers` 역할별 서버 구조는 목표 설계로 남겨 둔다(아직 역할 분리 전).
- `model_servers`에 서버를 하나 추가하고, 원하는 역할의 `server`를 바꾸면 된다. 코드는 바꾸지 않는다.
- RunPod은 vLLM 워커가 OpenAI 호환 주소를 제공한다. Ollama를 Pod에 올려도 같은 `/v1` 형식이다.
- 개인정보(NFR-08): 요구사항은 "로컬 또는 **팀이 운영하는** 모델 서버"만 허용한다. 팀 계정의 RunPod은 허용 범위로 보되, 외부 AI API(OpenAI·Claude 등)는 쓰지 않는다.
- 임베딩 모델을 서버만 옮기는 것은 문제없지만, **모델 자체를 바꾸면 전체 재색인**이 필요하다 (아래).

### 임베딩과 pgvector
- 청크 테이블에 `embedding vector(<dim>)`과 `embedding_model`(만든 모델명)을 저장한다.
- 벡터 인덱스: HNSW, 코사인 거리. 모든 검색에 `company_id` 조건을 붙인다 (NFR-04).
- 하이브리드 점수 = 벡터 유사도 × w + 키워드(`pg_trgm` 유사도·오류코드 일치) × (1−w). 가중치·기준 점수는 `config.yaml` `rag`.
- 임베딩 모델이나 `dim`을 바꾸면 컬럼 차원이 바뀌므로 마이그레이션 + 전체 재색인이 필요하다. 백엔드 시작 시 `embedding_model`이 설정과 다른 청크가 있으면 경고를 남긴다.

### 답변 스트리밍 (SSE)
- `POST /api/customer/conversations/{id}/messages`에 스트림 응답 옵션을 둔다(또는 `/stream` 엔드포인트 분리).
- 이벤트: `step`(도구 시작·끝, 소요 시간) → `token`(answer 모델 출력 조각) → `done`(저장된 메시지: trace·sources·latency) / `error`.
- agent 단계는 스트리밍하지 않고 `step` 이벤트만 보낸다.
- 반영할 문서: 요구사항 정의서 IF-27, 화면 정의서 SCR-10 "답변 표시" (다음 개정 때).

### 관측
- 모든 모델 호출을 `model_usage`에 남긴다: 역할(agent/answer/vision/embedding)·서버 이름·모델·도구·토큰·지연·성공 여부 (FR-22).
- 관리자 SCR-02는 현재 화면을 유지한다. 모델 종류 색은 화면 정의서대로 대화(LLM)·이미지 인식·임베딩 3종을 쓰고, agent·answer는 둘 다 "대화"로 묶는다.

## 개발 환경 통일 (macOS · Windows)
| 대상 | 기준 | 파일 |
|---|---|---|
| Python | 3.12 | `backend/.python-version` (uv가 설치·선택), `backend/uv.lock` |
| Node.js | 24 LTS | `.nvmrc`, `frontend/package.json` `engines` (`>=24 <25`) |
| 의존성 설치 | `uv sync` / `npm ci` (lock 그대로) | `uv.lock`, `package-lock.json` |
| DB | PostgreSQL 17 + pgvector, `pg_trgm` (Docker) | `compose.yaml`, `infra/postgres/init/`, `.env.example` |
| 모델 서버 | Ollama (각자 PC에 직접 설치 — Docker 안에서 돌리면 mac은 GPU를 못 씀) | `config.yaml` `model_servers.local` |
| 비밀값 | 루트 `.env` (`.env.example` 복사) | `.env.example` |
| 줄바꿈 | LF (Windows 스크립트 `.bat/.cmd/.ps1`만 CRLF) | `.gitattributes` |
| 인코딩·들여쓰기 | UTF-8, 2칸(py 4칸), 끝 줄바꿈 | `.editorconfig`, `.vscode/settings.json` |
| 커밋 제외 | `.venv/`, `node_modules/`, `backend/data/`, `frontend/dist/`, `*.tsbuildinfo`, `.env` | 루트·하위 `.gitignore` |

- 코드 규칙: 파일 입출력은 항상 `encoding="utf-8"` 명시 (Windows 기본 인코딩 cp949 대비), 경로는 `pathlib`, 서버 주소는 `127.0.0.1` (Windows에서 `localhost`가 IPv6로 풀리는 문제 회피).
- 명령은 두 OS에서 같다. 환경변수 지정·파일 복사 문법만 다르므로 README에 두 가지를 적는다.

## 설계 개요 (기준 프로토타입 기준, 본 개발에서도 유지)
- 멀티 테넌트: 업체 정보·말투·답변 불가 메시지를 시스템 프롬프트에 넣고, 도구 목록을 업체 설정으로 거른다.
- 소형 모델 보완: 도구 없이 답하려 하면 매뉴얼 검색을 한 번 강제, 프롬프트에 날짜표, 예약은 `create_booking` 결과가 ok일 때만 확정 안내 (NFR-03).
- 모델 호출 실패 시 규칙 기반 플래너로 대체하고 오류 로그에 남긴다 (FR-23).
- 이미지 매뉴얼: 설명 메타데이터(caption)·태그를 청크로 저장하고 원본 이미지를 연결한다 (FR-11).
- 모든 답변에 호출한 도구·소요 시간·근거 매뉴얼(trace)을 저장한다 (FR-22).
