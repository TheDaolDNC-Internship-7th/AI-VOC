# AI VOC 상담 플랫폼 — 프로토타입

여러 업체가 등록하고, 고객이 업체를 골라 **그 업체가 설정한 매뉴얼·말투·도구대로 동작하는 AI 상담**을 받는 서비스의 교육용 프로토타입입니다.
팀 방향 논의용으로 최대한 가볍게 만들었습니다. 설계 설명과 논의할 점은 [docs/PROTOTYPE.md](docs/PROTOTYPE.md)에 있습니다.

| 구분 | 스택 | 비고 |
|---|---|---|
| 프론트엔드 | React 19 + TypeScript + Vite (`frontend/`, 포트 3000) | 차트는 라이브러리 없이 SVG |
| 백엔드 | Python FastAPI + uv (`backend/`, 포트 8000) | API 문서 http://127.0.0.1:8000/docs |
| DB | SQLite (`backend/data/voc.db`, 자동 생성) | 본 개발: PostgreSQL + pgvector |
| AI | `fake`(기본, 모델 없이 동작) / `openai`(Ollama·llama-server 등 OpenAI 호환) | `backend/config.yaml` |

## 개발 환경 (macOS · Windows 공통)

팀원 OS가 섞여 있으므로 아래 버전과 설정 파일을 기준으로 맞춥니다.

| 항목 | 기준 | 정해 두는 파일 |
|---|---|---|
| Python | 3.12 (uv가 자동 설치·선택) | `backend/.python-version`, `backend/uv.lock` |
| 패키지 관리 (백엔드) | [uv](https://docs.astral.sh/uv/) | `backend/pyproject.toml`, `backend/uv.lock` |
| Node.js | 24 LTS | `.nvmrc`, `frontend/package.json`의 `engines` |
| 패키지 관리 (프론트) | npm (`npm ci`로 lock 그대로 설치) | `frontend/package-lock.json` |
| 줄바꿈·인코딩 | LF + UTF-8 | `.gitattributes`, `.editorconfig`, `.vscode/settings.json` |

- 가상환경(`backend/.venv`), `node_modules`, `backend/data`, `frontend/dist`는 OS마다 내용이 달라 커밋하지 않습니다. 각자 아래 명령으로 만듭니다.
- 의존성을 추가할 때는 `uv add <패키지>` / `npm install <패키지>`로 lock 파일까지 함께 커밋합니다.
- 처음 clone할 때 Windows에서는 `git config --global core.autocrlf false`를 권장합니다 (`.gitattributes`가 LF로 맞춰 줍니다).

## 실행

명령은 macOS(zsh)와 Windows(PowerShell)에서 같습니다.

```bash
# 1) 백엔드 (첫 실행 때 Python 3.12·패키지 설치, 데모 업체·사용자·매뉴얼 자동 생성)
cd backend
uv sync
uv run python -m app

# 2) 프론트엔드 (다른 터미널)
cd frontend
npm ci
npm run dev
```

브라우저에서 http://localhost:3000 을 열고 데모 계정을 고르면 로그인됩니다(비밀번호 없음).

| 역할 | 데모 계정 | 해볼 것 |
|---|---|---|
| 시스템 관리자 | 시스템관리자 | 사용 모델 현황 그래프, 오류·감사 로그, CRM에서 '그린펫 동물병원' 승인 |
| 업체 | 정하늘 (온누리 가전서비스) 외 | 인사 메시지·사용 도구 바꾸기, 매뉴얼·이미지 등록, 검색 테스트 |
| 고객 | 김민준 외 | 업체 선택 → "세탁기에 OE 가 떠요", "내일 오후 3시 예약해 주세요", 사진 첨부 |

데이터를 처음 상태로 되돌리려면 백엔드를 끄고 `backend/data` 폴더를 지운 다음 다시 실행합니다.

## 실제 모델 연결 (선택)

```bash
ollama pull qwen3.5:4b          # 대화 + 이미지 인식 (tool calling 지원 모델)
ollama pull bge-m3              # 임베딩 (선택)
cd backend

# macOS / Linux
VOC_AI_MODE=openai VOC_EMBED_MODE=openai uv run python -m app

# Windows PowerShell
$env:VOC_AI_MODE="openai"; $env:VOC_EMBED_MODE="openai"; uv run python -m app
```

모델 이름과 서버 주소는 `backend/config.yaml`의 `ai`·`embedding` 항목에서 바꿉니다. 코드는 수정하지 않아도 됩니다.
임베딩 모드를 바꾸면 이미 저장한 벡터와 차원이 달라지므로 `backend/data`를 지우고 다시 실행해야 합니다.
CPU에서 qwen3.5:4b를 쓰면 답변 하나에 15~40초쯤 걸립니다.
