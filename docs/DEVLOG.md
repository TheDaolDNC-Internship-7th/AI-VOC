# DEVLOG.md

날짜 단위로 기록한다. (2026-12-08 오후부터 커밋 버전 번호를 쓰지 않음 — 이전 항목의 vX.XX는 당시 커밋 표기)

## 2026-12-11 — 지식 검토: 중간 저장·이어서, 표 머리글 제외
- 문제 1: 검토 단어가 많으면 하다가 창을 닫을 때(바깥 클릭·ESC 포함) 입력이 모두 사라져 처음부터 다시 해야 했음.
  → `PUT /api/company/knowledge/{id}/review/draft` 중간 저장(본문·청크는 그대로). 창을 닫으면 자동 저장, 다시 열면 입력값을 채우고 안 본 첫 쪽부터. 본 쪽에 ✓ 표시, '본 쪽만 반영'으로 일부 먼저 반영하고 나머지는 남김.
- 문제 2: Qwen이 표를 만들며 붙인 머리글('항목' 등)이 원본 OCR에 없어 검토에 올라옴 — 업체 담당자는 무슨 뜻인지 알 수 없음. 표 설명 문장도 `| - …` 마크다운 그대로 앞 120자만 보여 단어가 안 보이는 경우가 있었음.
  → 표 머리글 줄은 대조에서 제외(이미 등록된 결과도 목록을 꺼낼 때 걸러 냄). 설명은 표·제목·굵게 기호를 지우고 단어 앞뒤 50자.
- 확인: 나비엔 스마트톡 앱 설명서(문서 42) 검토 28 → 27건('항목' 제외), 표 안 단어 설명에 모두 그 단어가 보임. pytest 79 통과(새 테스트 2개), 프런트 빌드 통과.
- 상세: `report/2026-12-11-review-draft.md`

## 2026-12-11 — 등록 실패 문서 '다시 색인' 버튼
- 문제: 갤럭시 북 NT740VJK 설명서(77쪽)를 RunPod으로 올렸더니 비전 모델 처리는 끝났는데 임베딩 첫 묶음에서 `520`(RunPod 프록시가 Pod 응답을 못 받음)으로 실패. 같은 묶음을 다시 보내면 2.6초에 정상 → 일시 오류. 그런데 화면에는 삭제 후 다시 올리는 방법뿐이라 77쪽을 비전 모델로 처음부터 다시 처리해야 했음.
- `POST /api/company/knowledge/{id}/reindex` + 지식 화면 오류 문서에 '다시 색인' 버튼. 저장된 비전 모델 결과를 재사용해 임베딩만 다시 함.
- 확인: 문서 43을 같은 처리 함수로 다시 색인 → 24초, 청크 220개, 검색 가능. pytest 77 통과(새 테스트 4개), 프런트 빌드 통과.
- 상세: `report/2026-12-11-reindex-button.md`

## 2026-12-11 — 업체·지식 전체 주고받기 (`kb_export --all`)
- 팀원에게 지금 DB의 업체와 업체 지식을 그대로 복사하도록 `app.kb_export --all` 추가. zip 형식 2: 업체 설정(소개·영업시간·인사 메시지·말투·도구 등)·업체 담당자 계정·등록 완료 문서·청크(임베딩)·파일, 비전 모델 결과 JSON과 쪽 이미지까지.
- `app.kb_import`: 없는 업체는 설정 그대로 만들고 담당자 계정도(같은 이메일 없으면) 만듦. 있는 업체는 설정을 두고 없는 문서만 추가. `--replace`면 같은 제목 문서 교체 + 업체 설정 덮어씀. 비전 모델 결과 JSON 안 쪽 이미지 경로를 새 문서 id로 바꿈. 예전 형식 1 zip도 읽음.
- 확인: 실제 DB를 내보내(업체 9곳, 문서 11개, 11.9MB) 임시 테스트 DB로 가져옴 → 업체 9곳 설정 일치, 담당자 9명, 청크 이미지·쪽 이미지 파일 누락 0, BN81 비전 모델 결과 경로 정상. 다시 가져오면 모두 건너뜀, `--replace`는 설정 덮어쓰기·옛 파일 정리 확인. 테스트 DB는 삭제. pytest 49 통과.
- 상세: `report/2026-12-11-kb-export-all.md`

## 2026-12-11 — 비전 모델(Qwen) 지식 등록 운영 연결 (`feat/vlm-ingest`)
- 구조가 크게 바뀌어 dev와 분리한 `feat/vlm-ingest` 브랜치에서 작업.
- runpod 프로필의 PDF·HWP 등록을 `extractors/vlm.py`로: 쪽 이미지 → Qwen 마크다운(글자 PDF 쪽은 PDF 글자 참고) → 앞부분 목차 기준 제목 단계 정리 → 제목 경로 + 표 머리글 반복 청킹. 보호 장치(잘림·반복·한자 섞임 → 재시도 → 그 쪽만 기존 추출로 대체). 로컬 프로필은 기존 경로 그대로 (`config.yaml` `pdf_vlm.enabled: auto`).
- 스캔 쪽은 OCR과 다른 단어를 '검토 N건'으로 표시, 지식 화면 검토 창에서 원본 쪽 이미지와 비교해 고침 → 고친 쪽 마크다운만 바꿔 다시 색인(비전 모델 재호출 없음). 처리 중 `12/53쪽` 진행 표시.
- `ai.chat`에 요청 옵션(`options`: temperature·max_tokens)과 `finish_reason` 반환 추가. `knowledge_docs.progress`·`review_count` 컬럼 추가(자동 ALTER).
- 확인: pytest 46 통과(새 테스트 7개), 프런트 빌드 통과. RunPod 실제 호출 — BN81 4쪽 37초(재시도 0), 나비엔 깨진 글자 2쪽 12초, 검토 단어 1개(원문 '네트웍'을 Qwen이 '네트워크'로 바꿈)를 잡아 API로 고침 → 재색인 약 3초, 청크에 반영. 테스트 문서는 지움(원본·결과·쪽 이미지 파일까지 삭제 확인).
- 그림 처리 변경: BN81 등록 결과 그림 청크가 11쪽 2개뿐이었음 — 기존 코드는 PDF에 박힌 래스터 그림만 잘라 내는데, 이 매뉴얼의 그림은 대부분 벡터(그리기 명령 약 1만 개). 그림을 잘라 설명을 붙이는 단계를 빼고, 모든 쪽 이미지(110dpi)를 저장해 `[그림: …]`이 든 청크에 붙임 → 상담 답변 근거에 그 쪽 그림이 보임. 청크 보기에 쪽 이미지 미리보기. 재색인 때 안 쓰는 그림 파일 정리.
- 확인: 샘성 BN81(문서 37) 저장된 결과로 재색인 44초(비전 모델 재호출 없음) → 청크 121개, 그림 설명 청크 28개 모두 쪽 이미지 연결, 11쪽 잘라 낸 그림 2개 삭제. 쪽 이미지 53장 약 5MB. pytest 47 통과.
- 상세: `report/2026-12-11-vlm-ingest.md`

## 2026-12-11 — RunPod 생각 모드 끄기 + 지식 등록 실험 2차 (검증·글자 PDF 참고)
- 수정: runpod 프로필이 `extra_body`를 빈 값으로 덮어써 상담이 생각 모드로 돌던 문제 → `config.yaml`의 `reasoning_effort: none`을 그대로 씀. 짧은 질문 답변 토큰 84 → 3.
- 실험 1 (OCR로 사후 검증): Qwen 결과 중 같은 쪽 OCR에 없는 단어를 '의심 단어'로 뽑으면 실제 오류 46개를 100% 잡음(의심 80개 중 57%가 실제 오류, 36/53쪽). 하지만 Qwen에게 고치게 하면 좋은 수정 14~23 / 나쁜 수정 8~13(꽂→꽃, 껐→꼈 등 스스로 오독) → 자동 수정은 쓰지 않고 '표시 후 사람 확인'이 맞음.
- 실험 2 (글자 PDF는 PDF 글자를 참고로): 본문 바꿔 쓰기 0, 숫자 누락 6/735(그림 속 단계 번호), 검색 top3 28/30(현재 글자 PDF 방식과 같음). 보호 장치(잘림·반복·한자 섞임 시 재시도)로 1쪽 재시도 후 해결.
- 채점 보정: 그림 설명 안 글자 포함, 마크다운 이스케이프(`\*`)·굵게 표시 무시.
- 상세: `report/2026-12-11-vlm-ingest-experiment.md` (2차 절)

## 2026-12-11 — 실험: 비전 모델(Qwen)로 매뉴얼을 마크다운으로 옮겨 청킹
- 목적: 스캔 매뉴얼을 OCR로 글자만 긁는 대신, RunPod의 qwen4:35b-a3b가 페이지 이미지를 보고 구조(제목·표·목록)까지 마크다운으로 옮기면 더 정확하고 잘 나뉘는지 확인.
- 방법: 운영 코드와 분리된 `app/experiments/vlm_md.py`. 샘성 BN81 게이밍 모니터 설명서(53쪽, 글자 PDF)를 이미지로만 넣고 PDF 글자 레이어를 정답으로 채점. 검색 질문 30개(`bn81_questions.yaml`)로 비교. 샘성 지식·DB는 건드리지 않음.
- 결과: Qwen은 숫자 토큰 누락 4/735(OCR 115/735), 검색 top3 27/30(OCR 25/30, 글자 PDF 28/30), 4개 동시 요청 시 53쪽 244초(쪽당 4.6초). 단, 뜻이 바뀌는 바꿔 쓰기가 드물게 생김(해제→해체, 흰색→황색, 휘도→확대, 중국어 글자 섞임). OCR을 참고로 주면 바꿔 쓰기는 사라지지만 OCR 오타를 따라가고 표에서 반복 출력 발생(검색 25/30).
- 발견: runpod 프로필이 `reasoning_effort: none`을 지워 상담 호출이 생각 모드로 돎(짧은 질문 토큰 약 28배).
- 상세: `report/2026-12-11-vlm-ingest-experiment.md`

## 2026-12-11 — 스캔 PDF OCR을 RunPod GPU로
- runpod 프로필이면 스캔·깨진 PDF 페이지의 OCR을 Pod의 GPU(PP-OCRv5, onnxruntime-gpu)에서 한다(Codex 작업). 백엔드가 페이지 PNG를 `POST {RUNPOD_BASE_URL}/ocr`로 보내고, 로컬 프로필은 기존 CPU RapidOCR 그대로.
- OCR 엔진 설정을 `extractors/ppocr.py`로 분리해 로컬·Pod가 같이 씀. Pod 서버 소스 `infra/runpod/ocr_server.py`(127.0.0.1:8001, 기존 게이트웨이 뒤, CUDA 아니면 시작 거부).
- PDF 추출 로그에 쪽별 OCR·비전 시간.
- 검토 후 보완: import 정렬, README의 OCR 모델 미리 받기 명령(`ocr._engine` → `ppocr.engine`) 수정, README·ARCHITECTURE·RUNPOD.md 정리.
- 확인: pytest 27 통과. 같은 스캔 쪽을 로컬 경로와 RunPod 경로(서버와 같은 JSON으로 흉내)로 읽어 결과 같음. 실제 Pod 호출은 담당자 환경에서 확인 필요.
- 상세: `report/2026-12-11-runpod-ocr.md`

## 2026-12-11 — RunPod 모델 프로필 (local ↔ runpod)
- 각자 PC의 DB·백엔드·프런트는 그대로, 모델만 팀 RunPod을 쓰도록 `.env` `VOC_MODEL_PROFILE=local|runpod` 추가(Codex 작업). `RUNPOD_BASE_URL`·`API_KEY`·`CHAT_MODEL`(필수)·`VISION_MODEL`(선택). 채팅·비전·임베딩이 RunPod으로. 시작 로그·`/api/health`에 프로필 표시. 팀원 안내: 루트 `RUNPOD.md`.
- runpod 프로필은 LLM 오류 시 규칙 기반 대체 없이 503 "상담 모델 호출에 실패했습니다".
- 검토 후 보완: 종합 테스트도 503(고객 화면과 동일, 실패 시 보낸 말을 입력창으로 되돌림). 고객 상담은 실패 시 저장한 질문·첨부·제목을 되돌림. import 정렬. README·ARCHITECTURE 갱신.
- 확인: pytest 27 통과, tsc 통과. 잘못된 RunPod 주소로 띄워 고객·비회원·종합 테스트 모두 503, 고객 대화에 질문이 남지 않음.
- 상세: `report/2026-12-11-runpod-profile.md`

## 2026-12-10 — 업체 더미데이터 정리 + 시작 시 자동 시드 제거
- 남긴 업체 9곳: 샘성·엘쥐·경동 나비엥·미소드림 치과의원·그린펫 동물병원·샤이니클리닉·무심사·쿠커·데롱기. 업종은 기존 값 유지.
- 삭제: 온누리 가전서비스, 한빛 생활가전(대화·메시지·고객 상담 이력, 한빛 문서 3건, 세탁기 데모 문서 4건). 온누리의 나비엔 문서 3건(AS 안내·스마트톡 앱·NCB310, 청크 419개)은 경동 나비엥으로 옮김(재색인 없음). 담당자 정하늘도 경동 나비엥으로.
- 시드: 백엔드 시작 때 `seed.ensure()` 호출 제거 → 지운 데이터가 다시 생기지 않음. 수동 `uv run python -m app.seed`, 사용자 0명인 빈 DB에서만 동작. 시드 목록도 위 9곳으로 맞춤(새 업체는 문서 없는 빈 업체).
- 백업: `backend/data/backups/`(git 제외) — 온누리·한빛 지식 zip, 삭제 행 JSON.
- 확인: pytest 25 통과, 경동 나비엥에서 "보일러 에러 02 물 부족" 검색 시 AS 안내 문서 검색됨.
- 상세: `report/2026-12-10-company-cleanup.md`

## 2026-12-10 — 병합 정리: dev ← dev_kims 충돌 "Accept both" 수정
- 비회원 상담(dev_kims)과 업체 종합 테스트(dev_lsh)가 각자 `agent.respond`에 "화면이 보낸 이전 대화" 처리를 넣어 충돌 → 양쪽 수락으로 `respond`·`_pending_from_history`·`Ctx.pending_question` 중복, 비회원 상담이 DB를 `None`으로 다시 읽어 문맥을 덮어쓰던 문제.
- `respond` 하나로: history 없음 = 저장된 대화(DB), 있음 = 화면이 보낸 대화(비회원 None, 종합 테스트 0). `_pending_from_history`는 `_pending_from_trace`를 같이 쓰는 dev_kims 쪽을 남김. `public.py` 중복 import 정리.
- 확인: pytest 25 통과, 고객·비회원·종합 테스트 세 경로 실제 호출.
- 상세: `report/2026-12-10-merge-fix-kims.md`

## 2026-12-10 — 업체 '종합 테스트' 탭
- 업체 관리 상단 탭 맨 오른쪽에 '종합 테스트' 추가 (`#/manage/company/test`).
- 기본: 저장된 업체 설정·지식으로 실제 상담 에이전트와 고객처럼 대화. 사진 첨부 포함, 고객 화면과 같은 답변·근거 매뉴얼.
- 개발자 모드(토글, 브라우저에 기억): 답변마다 에이전트 판단 이력(도구·입력·결과 요약·소요 시간)과 근거 문서(점수, 펼친 상태).
- 대화는 저장하지 않음: `POST /api/company/test-chat`이 이전 대화를 화면에서 받아 `agent.respond(history=)`로 넘김. '추가 정보 확인(clarify)' 뒤 이어서 묻기도 실제 상담과 같게 동작(`_pending_from_history`). 첨부 이미지는 응답 뒤 삭제. 업체가 승인 대기여도 테스트 가능. 감사 로그 `chat.test`·모델 사용량은 남음.
- 연속 대화는 실제 상담과 같다(이전 대화 최근 8개를 문맥으로, 추가 정보 확인 뒤 이어 묻기 포함). 사진만 보낸 메시지도 문맥에 넣도록 실제 경로와 맞춤.
- 확인: pytest 20 통과(새 6건), 메시지·대화 수 변화 없음, 고객 계정 403, 브라우저에서 개발자 모드 켜고 끄기·대화 초기화.
- 상세: `report/2026-12-10-company-test-chat.md`

## 2026-12-10 — UI 단순화 (덜어내기)
- 피드백: 재디자인이 너무 번잡함. 레이아웃은 와이어프레임대로, 색·테마·아이콘·글꼴만 바꾸고 채우는 것은 논리적으로 빈 곳만.
- 대문: 제목 + 입력창만 남김(빛 배경·안내 칩·추천 질문·업체 카드 삭제). 입력창의 Enter/Shift+Enter 안내 삭제.
- 사이드바: 접힘 상태는 열기 버튼만. 펼침 상태에서 업종·업체 아이콘, 개수, 하단 프로필 삭제.
- 채팅: 라우팅 선택지는 업체명 버튼, 연결은 진행 바만. 업체 상담 머리글은 업체명·업종만, 예시 질문 삭제.
- 관리 화면: 탭 아이콘·서버 상태·'상담 화면' 버튼 삭제(계정 메뉴에 있음). 업체 설정의 통계·미리보기·떠 있는 저장 바·도구 아이콘 삭제, 맨 아래 저장 버튼. API 등록의 도움말·인증 방식 삭제.
- 로그인 모달: 역할 설명·아이콘 삭제, 역할 탭은 세그먼트. 그라데이션은 단색으로. `lib/brand.tsx`와 쓰지 않는 CSS 삭제.
- 유지: 계정 메뉴(이름·역할·관리 화면·로그아웃), 스위치, Esc 닫기, 메시지 등장·입력 중 애니메이션.
- 후속 조정: 대문 배경 은은한 그라데이션, 제목 크게 + 부제 한 줄, 입력창 한 줄(첨부·입력·보내기 한 줄)로 바꾸고 제목과 간격 둠. 관리 화면 바로가기를 프로필 왼쪽에도 버튼으로 둠. 고객 계정 메뉴 구분선 겹침 수정. 사이드바 기본 열림, 업종 트리 기본 접힘.
- 상세: `report/2026-12-10-ui-simplify.md`

## 2026-12-10 — UI 디자인 다듬기 (테마·아이콘·움직임·표준 UI)
- 피드백: 첫 시안이 와이어프레임을 그대로 따름 → 레이아웃만 유지하고 시각 요소 재작성.
- 인디고 테마 토큰, 공용 SVG 아이콘 세트, Switch·드롭다운·Esc 닫기·포커스 링 등 표준 UI, 메시지 등장·입력 중·연결 진행·탭 밑줄 애니메이션(reduced-motion 존중).
- 채운 부분: 추천 질문, 업체 카드(상담 시간·사진 상담), 날짜별 대화 기록, 업체 설정 통계·미리보기·저장 바, API 등록 입력 검증·도움말.
- 공개 업체 API에 `closed_days` 추가(지금 상담 가능 표시).
- 확인 중 수정: 저장 바 미표시(페이지 애니메이션 transform → fill-mode backwards), 탭 전환 시 스크롤 맨 위로, 로그인 모달 높이 고정, 도구 개수에서 예전 키(`booking`) 제외, 상담 화면 배경 끊김.
- 상세: `report/2026-12-10-ui-redesign.md`

## 2026-12-10 — UI 개편: 공통 대문·라우팅 AI·역할별 관리 화면 (와이어프레임 시안)
- 와이어프레임(Customer Support Flow, 7장) 반영. 모든 사용자가 같은 대문에서 시작하고, 로그인 후 오른쪽 위 계정 메뉴에서 역할별 관리 화면으로 들어감.
- 대문: 가운데 입력창 + 접이식 사이드바(업체 검색, 업종별 업체 선택, 대화 기록) + 로그인 모달.
- 라우팅 AI: 업체명·업종 키워드로 업체를 고르고, 모호하면 브랜드를 되묻고 선택지 제공 → 업체 AI 상담원으로 연결. 처음 문의는 업체 채팅 입력창에 채워 둠. **키워드 대역(시안)**, LLM 라우팅 미구현.
- 업체 상담: 비로그인도 화면 진입·인사 확인 가능, 보낼 때 로그인 요구(고객만). 첫 메시지 때 대화 생성.
- 관리 화면: 업체(업체 설정·지식 등록·API 등록·상담 현황), 시스템(사용 모델 현황·로그·CRM). 업체 설정은 기존 '기본 정보'+'상담 설정'을 합침. 외부 API·웹 검색·선택지 제공 도구와 API 등록은 화면만(준비 중 / 브라우저 저장).
- 백엔드: 비로그인 업체 목록 `GET /api/public/companies` 추가 (읽기 전용).
- 확인: tsc 통과, 브라우저에서 대문 → 라우팅 → 업체 연결 → 로그인 → 상담 저장 → 사이드바 기록, 업체·시스템 관리 화면 이동, 콘솔 오류 없음.
- 상세: `report/2026-12-10-ui-portal.md`

## 2026-12-10 — 시드 업체 "무심사"(의류 쇼핑몰) 추가
- `seed.py` `COMPANIES` 끝에 추가: 업체·담당자(서지우, cs@musimsa.example)만, 지식 문서 없음 (담당자가 화면에서 등록)
- 도구 `search_manual`·`analyze_image`, 평일 09:00~18:00 (주말 휴무)
- 기존 DB도 백엔드 재시작 때 `seed.ensure()`가 빠진 업체만 추가 (개발 DB에서 id 5로 생성 확인, 두 번째 실행은 변경 없음)
- 상세: `report/2026-12-10-seed-musimsa.md`

## 2026-12-09 (늦은 밤) — 지식 주고받기(내보내기·가져오기), PDF 그림 설명 끄기 옵션 (`dev_lsh`)
- 배경: 팀원 노트북 사양이 낮아 PDF 하나 등록에도 오래 걸림. DB 전체 복사는 대화·계정·로그까지 덮어쓰고 업로드 파일이 빠져서 제외.
- `app.kb_export` / `app.kb_import`: 업체 하나의 지식만 zip으로 주고받음. 업체 이름으로 매칭, id·파일 경로 재생성, 임베딩 설정 불일치 시 거부.
- `pdf_images.caption`: PDF 그림마다 비전 모델을 부르는 단계를 끌 수 있게 함 (스마트톡 설명서 그림 27장).
- 버그 수정: 화면에서 문서를 지우면 원본만 지우고 PDF에서 잘라낸 그림은 남던 문제 → `rag.delete_document`로 함께 삭제.
- 확인: 임시 DB(voc_kbtest)에 문서 3개(419청크) 가져오기, 건너뛰기, `--replace`, 파일 누락 0, 검색 정상, 임베딩 차원 불일치 거부. pytest 8개 통과.
- 상세: `report/2026-12-09-kb-transfer.md`

## 2026-12-09 (밤) — PDF 일부 페이지가 깨진 글자로 등록되던 문제 수정 (`dev_lsh`)
- 증상: 나비엔 스마트톡 설명서 PDF에서 p.3~6 등 13쪽이 OCR 없이 깨진 글자 그대로 청크가 됨. p.7 등은 정상.
- 원인 1: macOS가 한글 파일명을 NFD로 보내 제목의 `[가-힣]` 판별이 실패 → `expect_korean=False` → 약한 판별 규칙만 적용.
- 원인 2: 깨진 글자에 옛한글 자모(U+1100~11FF)가 섞여 있으면 "한글 2자 이상"으로 보고 OCR을 건너뜀. 자모가 0~1개인 쪽만 OCR → 쪽마다 결과가 달랐다.
- 수정: 업로드 파일명·제목 NFC 정규화(`routers/company.py`), `_looks_broken`은 완성형 음절만 한글로 세고 엉뚱한 문자권 검사를 언어와 무관하게 적용(`extractors/pdf.py`). 회귀 테스트 `tests/test_pdf_broken.py`.
- 확인: 24쪽 모두 OCR로 정상 추출, 로컬 DB의 문서 17 재색인(51청크). pytest 8개 통과.
- 상세: `report/2026-12-09-pdf-broken-text.md`

## 2026-12-09 (저녁) — 스캔본 지원 확정, OCR 줄 누락 수정, README 정리 (`dev_lsh`)
- 결정: 스캔본 매뉴얼 지원은 필수
- RapidOCR 사용 확인: 첫 OCR 때 모델(검출 4.6MB + 한국어 인식 12.9MB)을 `.venv`로 받아 onnxruntime으로 실행. Ollama 모델이 아니라 `ollama list`에는 안 나옴
- 평가용 보일러 매뉴얼을 200dpi 스캔 PDF(3쪽)로 만들어 시험: 원문 유사도 0.82, 50줄 중 11줄 누락 → 원인은 글자 방향 분류기(cls)의 오판
  - `extractors/ocr.py`: `Global.use_cls: False` → 유사도 0.995, 평가 정답 문구 14/22 → 20/22. 해상도(180~300dpi)·점수 기준·검출 크기 조정은 효과 없음
  - 스캔 PDF로 검색 평가: 39/45 (텍스트본 41/45). 틀린 2개는 글자 오인식(꽂→꽃, 밸→벨)
- README: 산출물 링크(`deliverables/`), 임베딩 기본값(bge-m3) 안내, LibreOffice 설치, 매뉴얼 형식·OCR 모델 다운로드, 테스트·검색 평가 명령
- 지식 등록 화면 안내 문구를 스캔본 지원으로 수정
- 중복 ERD pptx(`deliverables/200_분석설계/230_화면정의/`, 260_ERD와 같은 파일) 삭제
- 상세: `report/2026-12-09-scan-ocr.md`

## 2026-12-09 (오후) — dev 병합 현황 정리, 병합 충돌 코드 해결
- `dev`에 PR #3(`dev_kims` 백그라운드 등록·임베딩 묶음 요청), #4(`feat/chunking`), #5(`jh` PDF 추출·OCR·HWP·pgvector) 병합
- `dev ← jh` 충돌을 "둘 다 허용"으로 합쳐 생긴 중복 정리 (사용자 커밋 `8ec6bb9`, `176d11b`)
  - `rag.py`: `chunk_text`는 문장 단위 버전 하나로(전각 ！？ 추가), 검색은 pgvector 후보 검색(`score_chunks`) + 앞뒤 청크 붙이기(`expand`)
  - `config.yaml`: `embedding.dim` 1024 하나로. `uv.lock`: `jh` lock 기준으로 다시 생성
  - 확인: pytest 6개 통과, 검색 평가 41/45 (`min_score` 0.25 유지)
- 작업 브랜치 `dev_lsh`를 `dev`(`176d11b`)에서 새로 생성
- 문서: ARCHITECTURE 현재 코드·ERD 차이·병합 후 문제 표, DEV_PLAN Phase 1 상태, 산출물 경로 `docs/refs/` → `deliverables/200_분석설계/` (ARCHITECTURE·DEV_PLAN·PRD)
- 상세: `report/2026-12-09-status-after-merge.md`

## 2026-12-09 — 청킹 개선·앞뒤 청크 붙이기·검색 평가 세트 (`feat/chunking`)
- `rag.chunk_text()`: 글자 수로 자르던 방식 → 문장 단위로 500자까지 묶음. 겹침(80자)도 문장 단위. 마크다운 제목 경계는 그대로
- 검색 결과에 같은 문서의 앞뒤 청크(`rag.neighbor_window: 1`)를 붙여 LLM에 전달 (`expand()`, `join_chunks()`). `agent.py`는 `context`를 근거로 사용
- `backend/evals/`: 평가용 보일러 매뉴얼 + 질문 45개 + `run_rag.py` (임시 DB `voc_eval`을 만들고 끝나면 지움)
- 평가 (bge-m3): 답 있는 36개 모두 상위 3 안 또는 앞뒤 청크에 정답. 앞뒤 붙이기로 경계에 걸친 질문 1개 추가 해결 (35 → 36)
- `rag.min_score` 0.2 → 0.25 (45개 중 40 → 41). 같은 업종인데 매뉴얼에 없는 질문(보일러 교체 비용 등)은 점수로 못 거름 → LLM 프롬프트가 처리
- pytest 도입 (`uv add --dev pytest`), `backend/tests/test_chunking.py` 6개
- 상세: `report/2026-12-09-chunking-eval.md`

## 2026-12-08 (저녁) — DB 연결 안정화·스키마 통일·SQLite 제거 (`dev_lsh`)
- `backend/app/db.py`: 전역 연결 1개 → `psycopg_pool` 연결 풀(1~10). 호출마다 연결을 빌리고 성공 commit / 예외 rollback → SQL 오류 후 전체 실패 문제 해결. `init()`/`close()` 추가, DB 미기동 시 안내 메시지
- 스키마 통일: `infra/postgres/init/02-ai-voc-schema.sql` → `backend/app/schema.sql`로 옮기고 `db.py`의 `SCHEMA` 문자열 삭제. init SQL은 확장(01)만
- SQLite 제거: `seed.py` 이관 코드·`import sqlite3`, `config.yaml` `storage.db_path` 삭제, 로컬 `backend/data/voc.db` 삭제
- `config.database_url()`: `.env`의 `DATABASE_URL`도 읽고 `postgresql+psycopg://` 형식을 변환, `.env` 값 뒤 주석 무시
- `config.yaml`: AI 기본 모드 = Ollama(`openai`) 주석 정리
- 의존성: `psycopg[binary,pool]` (`psycopg-pool` 추가, `uv.lock` 갱신)
- 검증: 격리 DB에서 전체 API·채팅·시드, SQL 오류 후 복구, 동시 쿼리 16개, DB 미기동 메시지 확인
- 상세: `report/2026-12-08-db-fixes.md`

## 2026-12-08 (오후) — 1차 구현 현황 점검, 커밋 규칙 변경
- 팀원 커밋 반영 확인 (`dev`)
  - `456d858`, `6c138e7`: 물리 ERD(260) 추가·수정, 요구사항·화면 정의서 docx 원본 추가
  - `e4d8cd8` "업체 DB 저장 및 LLM 간단한 대화": SQLite → PostgreSQL(psycopg 3) 전환, 스키마 자동 생성(`db.py`, `infra/postgres/init/02-ai-voc-schema.sql`), 옛 SQLite 업체·사용자 이관, `ai.mode` 기본값 `openai`
- 점검 결과 (격리한 테스트 DB에서 실행): 전체 API·채팅(매뉴얼 검색·예약·예약 조회)·지식 등록·검색 테스트 정상, 프론트 빌드 통과
  - 발견한 문제: SQL 오류 1회 후 모든 DB 요청 실패(롤백 없음), 스키마 정의 이중 관리, ERD 대비 타입·pgvector·제약 미반영 → ARCHITECTURE "ERD(260) 대비 구현 차이", "1차 구현에서 확인된 문제"
- `.gitignore`: Office·LibreOffice 잠금 파일(`~$*`, `.~lock.*#`) 추가
- `.env.example`: `DATABASE_URL`을 비워 둠 (기존 `postgresql+psycopg://` 형식은 psycopg가 거부함, 비우면 `POSTGRES_*`로 조합)
- README: AI 기본 모드(openai) 안내, 옛 SQLite 이관 주의, 포트 충돌 안내, 커밋 규칙을 Conventional Commits로 변경
- 커밋 규칙 변경: 버전 번호 대신 기능 단위 `feat`/`fix`/`docs`/`refactor`/`chore`… (`docs/CLAUDE.md`, README)
- 상세: `report/2026-12-08-impl-status.md`

## 2026-12-08 — 아키텍처 결정 (커밋 v0.02)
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

## 2026-12-08 — 기준 프로토타입·개발 환경 (커밋 v0.01)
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
