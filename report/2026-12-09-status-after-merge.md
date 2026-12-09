# 2026-12-09 dev 병합 후 현황 정리

브랜치: `dev_lsh` (기준 `dev` `176d11b`)

## 체크리스트
- [x] git 기록 확인: PR #3 `dev_kims`, #4 `feat/chunking`, #5 `jh` 병합
- [x] `dev ← jh` 병합 충돌 코드 정리 (`rag.py`, `config.yaml`, `uv.lock`) — 사용자가 `8ec6bb9`, `176d11b`로 커밋
- [x] 작업 브랜치 `dev_lsh` 생성
- [x] 변경 코드 분석 (추출기, 백그라운드 등록, pgvector, 시드, 화면)
- [x] 문서 갱신: ARCHITECTURE, DEV_PLAN, PRD(산출물 경로), DEVLOG
- [ ] README 갱신 — 사용자 확인 후 (아래 "남은 일")

## 요약

### 들어온 작업
| PR | 브랜치 | 내용 |
|---|---|---|
| #3 | `dev_kims` | 지식 등록을 백그라운드로 처리(`processing → ready/error`), 화면은 3초마다 상태 확인, 서버 재시작으로 중단된 문서는 `error` 표시. 임베딩을 32개씩 나눠 요청 |
| #4 | `feat/chunking` | 문장 단위 청킹, 검색 결과에 앞뒤 청크 붙이기, 검색 평가 세트, `min_score` 0.25, pytest |
| #5 | `jh` | 형식별 추출기(`services/extractors/`), PDF는 PyMuPDF + 필요한 페이지만 RapidOCR, 표·그림 청크, HWP/HWPX(LibreOffice 변환), pgvector 저장·검색, 재색인 명령, 시드 보강. 청크 1400자/겹침 140자 |
| `5f04401` | `dev_kims` | 산출물을 `docs/refs/` → `deliverables/`로 이동, WBS·전략 제안서 추가, `log/` 작업 이력 |

### 지금 매뉴얼 등록에서 채팅까지의 흐름
1. 업체가 파일 업로드 (TXT·MD·PDF·HWP·HWPX·이미지, 최대 20MB) → 바로 응답, 상태 `처리 중`
2. 백그라운드에서 추출
   - PDF: 페이지마다 PyMuPDF로 글자를 읽고, 큰 글자는 제목(`##`)으로 표시
   - 글자가 없거나 깨진 페이지만 한국어 OCR
   - 표는 `열: 값` 형식의 표 청크로 따로 만듦
   - 그림은 잘라서 저장하고, 비전 모델이 쓴 설명을 붙여 이미지 청크로 만듦
3. 문장 단위 청킹(1400자, 겹침 140자) → bge-m3 임베딩 → `knowledge_chunks.embedding_vector`(pgvector)에 저장 → `ready`
4. 고객 질문 → 에이전트가 `search_manual` 호출
   - pgvector로 후보 20개를 고름
   - 코사인 + 키워드 점수로 다시 정렬
   - 상위 3개 중 0.25 이상만 남김
   - 남은 청크에 앞뒤 청크를 붙여 LLM 근거로 전달

### 병합 충돌 정리 (왜·어떻게)
"둘 다 허용"으로 합쳐 같은 이름의 함수와 설정 키가 두 벌씩 남았다. 파이썬과 YAML은 뒤에 있는 것을 쓰기 때문에 다음 문제가 있었다.
- 매뉴얼 검색이 jh가 없앤 TEXT 임베딩 컬럼을 읽다가 오류
- `embedding.dim`이 512로 적용됨
- `uv.lock` 문법이 깨져 `uv sync` 실패

정리 내용:
- 청킹은 테스트가 있는 문장 단위 버전 하나로 남겼다.
- 검색은 jh의 pgvector 후보 검색 위에 앞뒤 청크 붙이기를 연결했다.
- `dim`은 1024로 정했다.
- lock은 jh 쪽 lock을 기준으로 다시 생성했다.

## 검증
- `uv run pytest`: 6개 통과
- `uv run python -m evals.run_rag`: pgvector로 등록부터 검색까지 실행
  - 답 있는 질문 36개 모두 정답 청크가 상위 3 안에 듦 (1등 33개)
  - `min_score` 0.25에서 41/45
- `frontend`: `tsc --noEmit` 통과
- 백엔드 모듈 import 정상
- 확인하지 않은 것:
  - 서버를 띄운 실제 채팅
  - 실제 PDF·HWP 등록
  - OCR 동작

## 남은 일
| 항목 | 메모 |
|---|---|
| 스캔 PDF 안내 문구 | README와 지식 등록 화면은 "스캔본 지원 안 함"이라고 하지만, 코드는 텍스트가 없거나 깨진 페이지를 OCR한다. 어느 쪽이 의도인지 jh 확인 후 문구 수정 |
| README | 산출물 링크가 옛 경로(`docs/refs/`), 스캔 PDF 문구, pytest·평가 실행 방법 없음. 사용자 확인 후 수정 |
| 중복 파일 | ERD pptx가 `deliverables/200_분석설계/230_화면정의/`에도 한 부 있음 |
| HNSW 인덱스, `embedding_model` | 없음. 컬럼 이름도 ERD(`embedding`)와 다름 (`embedding_vector`) — Phase 1-5 |
| PDF 그림 설명 시간 | 그림마다 등록 중 비전 모델 호출. CPU에서 그림 많은 매뉴얼은 오래 걸릴 수 있음 → 실제 매뉴얼로 측정 |
| PyMuPDF 라이선스 | AGPL — 팀 확인 |
| 매뉴얼에 없는 같은 업종 질문 | 점수로 못 거름 → LLM이 거절하는지 대화로 확인 |
| DB 초기화 안내 | 옛 hash 임베딩 청크는 `embedding_vector`가 비어 검색되지 않음. `uv run python -m app.reindex` 또는 DB 초기화 |
