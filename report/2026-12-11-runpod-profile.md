# 2026-12-11 — RunPod 모델 프로필 (local ↔ runpod)

## 체크리스트
- [x] (Codex) `config.py`: `.env` `VOC_MODEL_PROFILE=local|runpod`, runpod이면 `RUNPOD_*`로 채팅·비전·임베딩 서버 교체, 필수 값 누락 시 시작 오류
- [x] (Codex) `agent.py`: runpod 프로필에서 LLM 오류 시 규칙 기반 대체 대신 예외
- [x] (Codex) `customer.py`·`public.py`: 모델 호출 실패 → 503
- [x] (Codex) `main.py`: 시작 로그·`/api/health`에 모델 프로필
- [x] (Codex) `.env.example` RunPod 항목, 루트 `RUNPOD.md` 팀원 안내
- [x] 보완: 종합 테스트(`company.py` test-chat)도 503
- [x] 보완: `TestChat.tsx` 실패 시 보낸 메시지를 지우고 입력창에 되돌림 (고객 화면과 동일)
- [x] 보완: 고객 상담 503 시 저장한 질문 메시지·첨부 파일·대화 제목 되돌림
- [x] 보완: `customer.py` import 정렬 (ruff I001)
- [x] README(RunPod 절, RUNPOD.md 링크)·ARCHITECTURE·DEVLOG 갱신

## 요약
**무엇을** 팀원 각자 PC에서 DB·백엔드·프런트는 그대로 두고, 모델(채팅·비전·임베딩)만 팀 RunPod으로 바꿔 쓸 수 있게 했다. `.env` 한 줄로 오간다.

**왜** 로컬 CPU에서 qwen3.5:4b는 답변당 15~40초라 테스트가 느리다. 같은 GPU 서버를 팀이 같이 쓰면 빠르고 결과도 같다.

**어떻게**
- `config.get()`이 `.env`를 읽어 프로필이 runpod이면 `ai` 설정을 `RUNPOD_*` 값으로 덮고 임베딩 모드를 openai로 둔다. 임베딩 모델명은 `config.yaml`의 `bge-m3` 그대로라, RunPod도 같은 가중치를 쓰면 재색인이 필요 없다.
- RunPod에서 실패를 규칙 기반 답변으로 숨기면 모델 품질 테스트가 왜곡되므로 503으로 드러낸다.
- 고객 상담은 사용자 메시지를 먼저 저장한 뒤 에이전트를 호출한다. 503이면 그 메시지가 답 없이 남아 다음 질문의 문맥에 섞이므로 지운다(화면은 원래 실패 시 입력창에 되돌림). 종합 테스트 화면도 같게 맞췄다.

## 검증
- pytest 27 통과, `tsc --noEmit` 통과, ruff F·I(변경 파일, 기존 `company.py` 줄 길이 경고 제외).
- 8002 포트에 `VOC_MODEL_PROFILE=runpod`, 닿지 않는 `RUNPOD_BASE_URL`로 띄워 확인:
  - `/api/health` → `model_profile: runpod`
  - 고객 상담 503, 메시지 수 변화 없음(인사 1건 그대로), 제목 "새 상담" 유지
  - 종합 테스트 503, 비회원 상담 503
  - 테스트로 만든 대화는 삭제.

## 남은 이슈
- 실제 RunPod 연결은 담당자가 주소·토큰을 전달한 뒤 확인 필요 (bge-m3 제공 여부 포함).
- 라우팅 AI(대문)는 원래 503 처리라 변경 없음.
