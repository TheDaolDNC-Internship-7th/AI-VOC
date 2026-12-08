# ARCHITECTURE.md

## 기술 스펙

### 고정 (비기능 요구사항)
- 프론트엔드 **React**, 백엔드 **FastAPI** — 변경 불가.
- macOS·Windows 공통 개발 환경 (아래 "개발 환경 통일").

### 현재 (Phase 0 · 기준 프로토타입)
| 항목 | 내용 |
|---|---|
| 프론트엔드 | React 19 + TypeScript + Vite (`frontend/`, 포트 3000, `/api` → 8000 프록시). 차트는 라이브러리 없이 SVG |
| 백엔드 | Python 3.12 + FastAPI + uvicorn, 패키지 관리 uv (`backend/`, 포트 8000, API 문서 `/docs`) |
| DB | SQLite `backend/data/voc.db` (자동 생성). 임베딩은 JSON 저장 + 파이썬 코사인 |
| AI | `backend/config.yaml`로 교체: `fake`(규칙 기반, 기본) / `openai`(Ollama·llama-server·vLLM 등 OpenAI 호환). 환경변수 `VOC_AI_MODE`, `VOC_EMBED_MODE` 우선 |
| 임베딩 | `hash`(글자 n-gram 해시, 기본) / `openai`(예: bge-m3) |
| 인증 | 데모 계정 선택 → `X-User-Id` 헤더 (보안 없음) |
| 상세 설계 | `docs/PROTOTYPE.md` (구성도, 에이전트·RAG·데이터 모델) |

### 본 개발 후보 (PROTOTYPE.md 2장)
- PostgreSQL + pgvector (+ pg_trgm), JWT/세션 인증, 작업 큐, 스캔 PDF·HWP 등 추출 파이프라인 — 팀 논의 후 확정.

## 개발 환경 통일 (macOS · Windows)
| 대상 | 기준 | 파일 |
|---|---|---|
| Python | 3.12 | `backend/.python-version` (uv가 설치·선택), `backend/uv.lock` |
| Node.js | 24 LTS | `.nvmrc`, `frontend/package.json` `engines` (`>=24 <25`) |
| 의존성 설치 | `uv sync` / `npm ci` (lock 그대로) | `uv.lock`, `package-lock.json` |
| 줄바꿈 | LF (Windows 스크립트 `.bat/.cmd/.ps1`만 CRLF) | `.gitattributes` |
| 인코딩·들여쓰기 | UTF-8, 2칸(py 4칸), 끝 줄바꿈 | `.editorconfig`, `.vscode/settings.json` |
| 커밋 제외 | `.venv/`, `node_modules/`, `backend/data/`, `frontend/dist/`, `*.tsbuildinfo`, `.env` | 루트·하위 `.gitignore` |

- 코드 규칙: 파일 입출력은 항상 `encoding="utf-8"` 명시 (Windows 기본 인코딩 cp949 대비), 경로는 `pathlib`, 서버 주소는 `127.0.0.1` (Windows에서 `localhost`가 IPv6로 풀리는 문제 회피).
- 명령은 두 OS에서 같다 (`uv run python -m app`, `npm run dev`). 환경변수 지정 문법만 다르므로 README에 두 가지를 적는다.

## 설계 개요 (기준 프로토타입)
```
[브라우저 :3000] React + Vite ──/api──▶ [FastAPI :8000]
                                          ├─ routers/  auth · admin · company · customer
                                          ├─ services/agent.py   플래너 + 도구 (search_manual, analyze_image,
                                          │                      check_available_slots, create_booking, list_my_bookings)
                                          ├─ services/rag.py     청크(500자/80 겹침) + 하이브리드 검색(벡터 0.5 + 키워드 0.5)
                                          ├─ services/ai.py      fake | OpenAI 호환
                                          ├─ services/booking.py · audit.py
                                          └─ SQLite data/voc.db + data/uploads/
```
- 멀티 테넌트: 업체 정보·말투·답변 불가 메시지를 시스템 프롬프트에 넣고, 도구 목록을 업체 설정으로 거른다.
- 이미지 매뉴얼: 설명 메타데이터(caption)·태그를 청크로 저장하고 원본 이미지를 연결한다.
- 모든 답변에 호출한 도구·소요 시간·근거 매뉴얼(trace)을 저장한다.
