# 2026-12-11 — 비전 모델(Qwen) 지식 등록 운영 연결

브랜치: `feat/vlm-ingest` (구조 변경이 커서 dev와 분리)
선행 실험: `report/2026-12-11-vlm-ingest-experiment.md`

## 체크리스트
- [x] RunPod 프로필 PDF·HWP 등록을 비전 모델 경로로 (`extractors/vlm.py`, `pdf_vlm.enabled: auto`)
- [x] 글자 PDF 쪽: 쪽 이미지 + PDF 글자 데이터 참고
- [x] 스캔·깨진 글자 쪽: 쪽 이미지만 + OCR 대조 의심 단어 저장
- [x] 보호 장치: 잘림·반복·한자/가나 → 재시도 → 그 쪽만 기존 추출로 대체
- [x] 앞부분(목차) 기준 제목 단계 정리
- [x] 제목 경로 청킹, 긴 표 머리글 반복
- [x] 결과 파일 저장 → 재색인·검토 반영 때 비전 모델 재호출 없음
- [x] 검토 API (`GET/POST /api/company/knowledge/{id}/review`)
- [x] 지식 화면: 처리 진행(`N/M쪽`), '검토 N건' 버튼, 검토 창(쪽 이미지 + 단어별 고침)
- [x] 문서 삭제 때 결과 파일·쪽 이미지 함께 삭제
- [x] 테스트 7개 추가, 문서 갱신
- [ ] 실제 스캔 매뉴얼 전체로 재확인 (연기 — 시간이 오래 걸림)
- [ ] 답변 품질 비교 (연기)
- [ ] `kb_export`에 비전 모델 결과 파일 포함 (지금은 청크만 넘어가고 검토 목록은 안 넘어감)

## 요약

### 무엇을
업체가 PDF 매뉴얼을 올리면, RunPod 모드에서는 Qwen(qwen4:35b-a3b)이 쪽마다 이미지를 보고 제목·표·목록 구조를 살린 마크다운으로 옮깁니다. 그 마크다운을 문서 구조(장 > 절 > 항)에 맞춰 청크로 나눕니다. 스캔된 쪽은 Qwen이 단어를 바꿔 쓸 수 있으므로, OCR 결과와 다른 단어를 업체가 확인하도록 표시합니다.

### 왜
기존 방식은 글자만 긁어 표 구조·제목 위계가 사라지고, 스캔 쪽은 OCR 오타가 그대로 들어갔습니다. 실험(BN81 53쪽)에서 'Qwen + PDF 글자 참고'는 본문 바꿔 쓰기 0, 검색 top3 28/30으로 기존 글자 PDF 방식과 같은 검색률에 표·제목 경로·그림 속 글자까지 얻었습니다. 스캔 쪽은 OCR 대조로 Qwen 오류를 100% 잡았지만 Qwen이 스스로 고치면 틀린 수정이 섞여, 표시 후 사람이 확인하는 방식을 택했습니다.

### 어떻게
| 단계 | 내용 |
|---|---|
| 쪽 판별 | `page.get_text()`가 비었거나 깨졌거나(`_looks_broken`) 통째 스캔이면 스캔 쪽 |
| ① 옮기기 | 150dpi PNG → `ai.chat`(vision_model, `max_tokens` 8192, 온도 0), 4쪽 동시. 글자 쪽은 프롬프트에 PDF 글자 데이터 첨부 |
| 보호 장치 | `finish_reason=length` / 같은 줄 15회 / 한자·가나 → 온도 0.3으로 재시도 → 실패 시 그 쪽은 PDF 글자 또는 OCR 결과로 |
| 검토 단어 | 스캔 쪽만 OCR(Pod `/ocr`) 실행, Qwen 결과의 한글 2글자 이상 단어 중 OCR(공백 제거)에 없는 것. 그림·아이콘 설명은 제외. 근접 OCR 단어·문장 맥락 저장, 쪽 PNG(110dpi) 저장 |
| ② 제목 정리 | 모든 제목 목록 + 앞 4쪽 마크다운(목차)을 채팅 모델에 주고 단계 0~4를 받아 `#` 개수를 고침(0이면 본문) |
| ③ 청킹 | 제목 경로를 `section`으로. 글 블록은 기존 `rag.chunk_text`, 표 블록은 머리글 + 구분선을 반복하며 `chunk_chars` 이하로 자름. 이스케이프(`\*`, `\~`)·굵게·`<br>` 제거 |
| 저장 | `kb/{업체}/extracted/{문서}_vlm.json` `{version, pages:[{page, md, source, retries, suspects, image}]}` |
| 검토 반영 | 고친 단어는 그 쪽 마크다운에서 모두 바꾸고 상태 `fixed`, 비워 두면 `kept`. 고친 것이 있으면 백그라운드 재색인 |

설정 (`config.yaml`):
```yaml
pdf_vlm:
  enabled: auto     # RunPod 프로필에서만. true/false 로 강제
  dpi: 150
  workers: 4
  max_tokens: 8192
```

변경 파일:
- `backend/app/services/extractors/vlm.py` (새 파일)
- `backend/app/services/extractors/__init__.py`, `hwp.py` — PDF는 `extract_pdf_auto`로
- `backend/app/services/ai.py` — `chat(options=…)`, 응답에 `finish_reason`
- `backend/app/services/rag.py` — 삭제 때 결과 파일, 완료 때 `progress` 비움
- `backend/app/routers/company.py` — 검토 API, 오류 때 `progress` 비움
- `backend/app/schema.sql` — `knowledge_docs.progress`, `review_count`
- `backend/config.yaml` — `pdf_vlm`
- `backend/tests/test_vlm_ingest.py` (새 파일)
- `frontend/src/pages/company/Knowledge.tsx` — 진행 표시, 검토 버튼·검토 창, 안내 문구
- `README.md`, `docs/ARCHITECTURE.md`, `docs/DEV_PLAN.md`, `docs/DEVLOG.md`

## 검증
- `uv run pytest -q` → 46 passed (새 7개: 보호 장치, 의심 단어, 제목 단계, 쪽을 넘는 제목 경로, 표 머리글 반복, 청크 재료, 검토 반영)
- `npm run build` 통과
- RunPod 실제 호출 (쪽 일부만 잘라서):
  - BN81 1·2·9·36쪽(글자 PDF): 37초, 재시도 0, 전부 `vlm_text`. 목차 표가 장별 표 청크로, 본문이 `제품 사용 시 올바른 자세` 경로로 나뉨
  - 나비엔 스마트톡 3·6쪽(깨진 글자 → 스캔 경로): 12초(쪽당 5.7초), 검토 단어 1개 — 원문 '네트웍'을 Qwen이 '네트워크'로 바꾼 것을 잡음(OCR 근접 '네트워')
- 화면 흐름(API로 확인, 크롬 확장 미연결): 업로드 → `processing · 청크·임베딩 중` → `ready`, `review_count 1` → 검토 목록·쪽 이미지(200 image/png) → `네트워크 → 네트웍` 반영 → 재색인 약 3초, 청크 제목에 '네트웍' 반영, 비전 모델 재호출 없음 → 문서 삭제 시 원본·결과 JSON·쪽 이미지 모두 삭제 확인
- 검토 창 화면 자체는 브라우저로 직접 보지 못함 → 업체 화면에서 확인 필요

## 추가: 그림을 쪽 이미지로 연결
- **문제:** BN81 등록 후 그림 청크가 11쪽 2개만 맨 뒤에 붙음. 기존 `_image_items`는 PDF에 박힌 래스터 그림(100×80 이상)만 잘라 내는데, BN81에서 래스터 그림은 11쪽의 2개뿐이고 나머지는 벡터 그림. 그 두 설명도 조이스틱을 '리모컨'으로 설명하는 등 품질이 낮고 본문 `[그림: …]`과 겹침.
- **변경:** 비전 모델 경로에서 그림 잘라 내기·설명 단계를 빼고, 모든 쪽 이미지(110dpi)를 저장해 `[그림: …]`이 든 청크의 `meta.image`에 그 쪽 이미지를 붙임. 블록 안 첫 그림이 있는 쪽 기준이고, 청크로 잘린 뒤 그림 설명이 없는 조각에서는 뺌. 상담 답변 근거(`image_url`)와 검색 테스트, 청크 보기에서 그림으로 보임. 재색인 때 새 청크가 쓰지 않는 그림 파일은 지움. 예전 결과 파일로 재색인하면 빠진 쪽 이미지만 채움.
- **확인:** 문서 37 재색인 44초 → 청크 121개(text 71, table 50, image 0), 그림 설명 청크 28개 모두 쪽 이미지 연결, `37_p11_i1·i2.png` 삭제, 쪽 이미지 53장. pytest 47 통과, 프런트 빌드 통과.

## 남은 점
- 53쪽 문서는 약 4~5분 걸림(쪽당 약 4.7초). 진행 표시로 보완.
- 쪽 경계를 넘는 절은 시작 쪽 번호로 표시됨.
- 번호 붙은 단계("3. 전원을 꺼주세요.")를 Qwen이 제목으로 쓰면 단계마다 작은 청크가 됨 — 제목 경로에 단계 문장이 들어가 검색에는 문제 없음. 이웃 청크 붙이기(neighbor_window)로 보완.
- 로컬 프로필로 재색인하면 저장된 결과 대신 기존 추출을 씀.
