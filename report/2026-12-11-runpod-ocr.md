# 2026-12-11 — 스캔 PDF OCR을 RunPod GPU로

## 체크리스트
- [x] (Codex) `extractors/ppocr.py` 새로 만듦: PP-OCRv5 엔진 설정(방향 분류기 끔)을 로컬·Pod 공용으로 분리, `engine(cuda)`
- [x] (Codex) `extractors/ocr.py`: runpod 프로필이면 페이지 PNG를 `POST {RUNPOD_BASE_URL}/ocr`(Bearer 토큰)로 보내고 `lines`를 받음. 로컬은 기존 CPU RapidOCR
- [x] (Codex) `extractors/pdf.py`: 쪽마다 OCR·비전 호출 시간 로그(`PageTimings`)
- [x] (Codex) `infra/runpod/ocr_server.py`: Pod용 OCR 서버(127.0.0.1:8001, PNG만, 80MB 제한, CUDA 아니면 시작 거부)
- [x] (Codex) `RUNPOD.md`: OCR도 RunPod 사용, Pod OCR 서비스 운영 방법
- [x] 검토: pytest 27 통과, 로컬·RunPod 경로 결과 비교
- [x] 보완: import 정렬(`pdf.py`, `ocr_server.py`)
- [x] 보완: README의 OCR 모델 미리 받기 명령이 없어진 `ocr._engine`을 가리키던 것 → `ppocr.engine`
- [x] README·ARCHITECTURE·DEVLOG 갱신, RUNPOD.md에 Pod 전용 파일 안내 추가

## 요약
**무엇을** RunPod 프로필에서 스캔 PDF 페이지의 한국어 OCR을 Pod의 GPU에서 한다. 채팅·비전·임베딩에 이어 OCR까지 Pod로 옮겨, 각자 PC에는 PDF 파싱과 DB만 남는다.

**왜** 로컬 CPU OCR은 한 쪽에 1~2초라, 스캔 매뉴얼이 길면 등록이 오래 걸린다. 비전 호출과 함께 쪽마다 시간을 로그로 남겨 어디가 느린지 볼 수 있게 했다.

**어떻게**
- 백엔드 → Pod: OCR할 페이지 PNG를 그대로 보낸다. 같은 `RUNPOD_BASE_URL`·토큰을 쓰므로 `.env`에 새 값은 없다.
- Pod: 기존 8000번 게이트웨이가 인증한 `/v1/ocr`만 127.0.0.1:8001 OCR 서버로 넘긴다(포트 추가 공개 없음). 응답은 `[글자, 점수, 상자 좌표]` 목록.
- 백엔드는 로컬 결과와 같은 규칙(점수 0.25 미만 제외, 표·그림 영역 제외, 위→아래·왼→오 정렬)으로 합친다. 엔진 설정이 `ppocr.py` 하나라 두 경로의 인식 조건이 같다.

## 검증
- pytest 27 통과. ruff(F, I)는 변경 파일에서 통과(기존 `extractors/__init__.py` F401 제외).
- 나비엔 스마트톡 설명서 1쪽을 로컬 경로와, `ocr_server.py`와 같은 JSON 직렬화로 흉내 낸 RunPod 경로로 읽음 → 결과 같음. 요청은 `…/v1/ocr`, `image/png`, PNG 바이트.
- 참고: 엔진을 처음 띄운 직후 첫 호출만 띄어쓰기 한 곳이 달랐다("본설명서" / 이후 "본 설명서"). 이번 변경과 무관한 기존 동작.

## 남은 이슈
- 실제 Pod `/v1/ocr` 호출과 속도는 담당자 환경에서 확인 필요.
- 8000번 게이트웨이, `start.sh`·`start-ocr.sh`는 Pod에만 있다. Pod를 다시 만들 수 있도록 `infra/runpod/`에 같이 두는 것을 권장.
- OCR 서버는 요청을 하나씩 처리한다(`HTTPServer`). 팀원 여럿이 동시에 스캔 PDF를 올리면 줄을 선다.
