# 2026-12-08 · 아키텍처 결정 반영 + 팀 세팅 가이드 (v0.02 예정)

## 체크리스트
- [x] `docs/refs/` 요구사항 정의서(8쪽)·화면 정의서(25쪽) 검토
- [x] 확정 사항 문서화: `dev`/`main` 브랜치, PostgreSQL + pgvector
- [x] AI 모델 연결 방식 설계 (ARCHITECTURE "AI 모델 연결")
  - [x] 모델 서버(`model_servers`)와 역할별 모델(`models.agent/answer/vision/embedding`)을 분리한 `config.yaml` 목표 구조
  - [x] agent·answer가 같을 때/다를 때 동작
  - [x] 클라우드 GPU(RunPod 등) 확장 방법, NFR-08(로컬·팀 운영 서버만) 해석
  - [x] 임베딩 모델 변경 시 재색인, pgvector 컬럼 차원
  - [x] SSE 스트리밍 이벤트 설계
- [x] 로컬 DB: `compose.yaml`, `infra/postgres/init/01-extensions.sql`, `.env.example`, `.gitignore`에 `!.env.example`
- [x] README를 팀 세팅 가이드로 다시 작성
- [x] PRD(비기능 4~6) / ARCHITECTURE / DEV_PLAN / DEVLOG 갱신

## 결정 사항 (사용자 답변)
| # | 항목 | 결정 |
|---|---|---|
| 1 | 모델 서버 | 각자 PC Ollama. 추후 RunPod 등 클라우드 GPU 도입 가능성이 높아 확장을 고려 |
| 2 | 에이전트/답변 모델 | 같을 수도, 다를 수도 있음 → 설정에서 분리 |
| 3 | 응답 스트리밍 | 넣어도 됨 (중요도 낮음) |
| 4 | 모델 설정 위치 | `config.yaml`만 |
| 5 | DB 실행 | Docker |
| 6 | 관리자 모델 화면 | 현재 상태(SCR-02) 유지 |

## 요약
- **무엇을**: 개발 착수 전에 AI 모델을 붙이는 방식과 로컬 DB 실행 방식을 확정하고, 팀원이 같은 환경을 만들 수 있게 README를 정리했다.
- **왜**: 모델은 바뀔 가능성이 높다(로컬 → 클라우드 GPU, 판단·답변 모델 분리). 코드를 고치지 않고 설정만으로 바꿀 수 있어야 한다. 팀원 OS도 섞여 있어 DB 실행 방식을 하나로 맞춰야 한다.
- **어떻게**:
  - 모델 통신은 OpenAI 호환 API 하나로 통일했다. 서버를 바꿔도 코드는 그대로다.
  - `config.yaml`은 "어디에(`model_servers`)"와 "무엇을(`models`)"을 분리했다. 역할마다 서버를 따로 가리킬 수 있다.
  - API 키는 `.env`에 두고, 설정에는 변수 이름만 적는다.
  - DB는 `pgvector/pgvector:pg17` 이미지 하나로 맞췄다. 확장(vector, pg_trgm)은 init SQL로 자동 설치된다.

## 검증 결과
- `docker compose config`로 `compose.yaml` 문법과 `.env` 기본값 치환을 확인했다.
- `git check-ignore`로 `.env.example`은 커밋 대상이고 `.env`는 제외되는 것을 확인했다.
- **확인 못 함**: Docker 데몬이 꺼져 있어 컨테이너를 실제로 띄워 보지 못했다. 팀원 첫 세팅 때 README 1-2의 확인 명령(`\dx`)으로 확인해야 한다.
- 코드(`backend/config.yaml`, `ai.py`)는 바꾸지 않았다. `config.yaml` 새 구조는 문서에만 있고, 본 개발에서 적용한다.

## 남은 이슈
- 백엔드·프론트 내부 구조(ARCHITECTURE "제안" 표)는 팀 확인이 필요하다.
- 요구사항 정의서·화면 정의서 개정이 필요하다.
  - IF-27, SCR-10: 스트리밍 반영
  - NFR-10: 역할별 모델 설정 반영
  - 시스템 구성 표: "qwen3.5:4b(대화·이미지 인식)"를 역할 4개로 나눠 적기
- RunPod 주소 형식은 사용할 서비스(Serverless vLLM / Pod + Ollama)를 정한 뒤 확정한다.
- winget 패키지 ID와 Windows 설치 절차는 Windows PC에서 직접 확인하지 못했다.
