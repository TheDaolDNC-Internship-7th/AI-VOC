# AI VOC 상담 플랫폼

여러 업체가 등록하고, 고객이 업체를 골라 **그 업체가 설정한 매뉴얼·말투·도구대로 동작하는 AI 상담**을 받는 서비스입니다 (교육용 프로젝트).

| 구분 | 스택 |
|---|---|
| 프론트엔드 | React 19 + TypeScript + Vite (`frontend/`, 포트 3000) |
| 백엔드 | Python 3.12 + FastAPI + uv (`backend/`, 포트 8000, API 문서 http://127.0.0.1:8000/docs) |
| DB | PostgreSQL 17 + pgvector (Docker, `compose.yaml`) |
| AI 모델 | 각자 PC의 Ollama (OpenAI 호환 API). 모델 교체는 `backend/config.yaml`에서만 |

| 문서 | 내용 |
|---|---|
| [docs/refs/](docs/refs/) | 요구사항 정의서(210), 화면 정의서(230) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 기술 스펙, AI 모델 연결 구조, 개발 환경 기준 |
| [docs/PRD.md](docs/PRD.md) · [docs/DEV_PLAN.md](docs/DEV_PLAN.md) · [docs/DEVLOG.md](docs/DEVLOG.md) | 요구사항 요약 · 개발 계획 · 작업 이력 |
| [docs/PROTOTYPE.md](docs/PROTOTYPE.md) | 프로토타입 설계 메모 |

---

## 1. 팀 공통 개발 환경

팀원 OS가 macOS·Windows로 섞여 있습니다. **아래 버전과 저장소의 설정 파일을 기준으로 맞추고, 각자 PC에서 임의로 바꾸지 않습니다.**

| 항목 | 기준 | 정해 두는 파일 |
|---|---|---|
| Python | 3.12 (uv가 자동 설치·선택) | `backend/.python-version`, `backend/uv.lock` |
| 백엔드 패키지 | uv (`uv sync`) | `backend/pyproject.toml`, `backend/uv.lock` |
| Node.js | 24 LTS | `.nvmrc`, `frontend/package.json`의 `engines` |
| 프론트 패키지 | npm (`npm ci`) | `frontend/package-lock.json` |
| DB | PostgreSQL 17 + pgvector + pg_trgm (Docker) | `compose.yaml`, `infra/postgres/init/`, `.env.example` |
| AI 모델 서버 | Ollama (PC에 직접 설치) | `backend/config.yaml` |
| 비밀값 | 루트 `.env` (커밋 금지) | `.env.example` |
| 줄바꿈·인코딩 | LF + UTF-8 | `.gitattributes`, `.editorconfig`, `.vscode/settings.json` |

### 1-1. 설치할 도구

| 도구 | macOS (Homebrew) | Windows (PowerShell, winget) |
|---|---|---|
| Git | `brew install git` | `winget install Git.Git` |
| uv | `brew install uv` | `winget install astral-sh.uv` |
| Node 24 | nvm: `nvm install` (저장소 루트에서, `.nvmrc` 읽음) | nvm-windows: `winget install CoreyButler.NVMforWindows` 후 `nvm install 24` · `nvm use 24` |
| Docker | Docker Desktop (`brew install --cask docker`) | Docker Desktop (`winget install Docker.DockerDesktop`, WSL2 필요) |
| Ollama | `brew install ollama` 또는 공식 설치 파일 | `winget install Ollama.Ollama` |
| 에디터 (권장) | VS Code — 저장소를 열면 권장 확장(EditorConfig, Python) 설치 안내가 뜹니다 | 같음 |

Windows는 clone 전에 한 번 실행합니다 (`.gitattributes`가 LF로 맞춥니다).
```powershell
git config --global core.autocrlf false
```

### 1-2. 처음 한 번 세팅

```bash
git clone https://github.com/TheDaolDNC-Internship-7th/AI-VOC.git
cd AI-VOC
git checkout dev

# 환경 변수 파일 만들기
cp .env.example .env                 # macOS
Copy-Item .env.example .env          # Windows PowerShell

# DB 띄우기 (Docker Desktop 실행 중이어야 함)
docker compose up -d
docker compose ps                    # STATUS 가 healthy 면 준비 완료

# AI 모델 받기 (Ollama 실행 중이어야 함, 수 GB)
ollama pull qwen3.5:4b               # 에이전트·답변·이미지 인식
ollama pull bge-m3                   # 임베딩

# 의존성 설치
cd backend  && uv sync   && cd ..
cd frontend && npm ci    && cd ..
```

확인:
```bash
docker compose exec db psql -U voc -d voc -c "\dx"     # vector, pg_trgm 이 보이면 OK
ollama list                                            # qwen3.5:4b, bge-m3 가 보이면 OK
```

---

## 2. 실행

명령은 macOS(zsh)와 Windows(PowerShell)에서 같습니다. 터미널 두 개를 씁니다.

```bash
# 터미널 1 — 백엔드 (첫 실행 때 데모 업체·사용자·매뉴얼 자동 생성)
cd backend
uv run python -m app

# 터미널 2 — 프론트엔드
cd frontend
npm run dev
```

브라우저에서 http://localhost:3000 을 열고 데모 계정을 고르면 로그인됩니다(비밀번호 없음).

| 역할 | 데모 계정 | 해볼 것 |
|---|---|---|
| 시스템 관리자 | 시스템관리자 | 사용 모델 현황 그래프, 오류·감사 로그, CRM에서 '그린펫 동물병원' 승인 |
| 업체 | 정하늘 (온누리 가전서비스) 외 | 인사 메시지·사용 도구 바꾸기, 매뉴얼·이미지 등록, 검색 테스트 |
| 고객 | 김민준 외 | 업체 선택 → "세탁기에 OE 가 떠요", "내일 오후 3시 예약해 주세요", 사진 첨부 |

### 실제 모델로 실행 (프로토타입)

기본은 모델 없이 동작하는 가짜 AI 모드(`fake`)입니다. Ollama 모델로 돌리려면:

```bash
cd backend

# macOS
VOC_AI_MODE=openai VOC_EMBED_MODE=openai uv run python -m app

# Windows PowerShell
$env:VOC_AI_MODE="openai"; $env:VOC_EMBED_MODE="openai"; uv run python -m app
```

CPU에서 qwen3.5:4b는 답변 하나에 15~40초쯤 걸립니다. 임베딩 모드를 바꾸면 저장된 벡터 차원이 달라지므로 `backend/data`를 지우고 다시 실행합니다.

---

## 3. 설정 바꾸기

### AI 모델
- **모델·모델 서버는 `backend/config.yaml`에서만 바꿉니다.** 코드는 수정하지 않습니다. 바꾼 뒤 백엔드를 재시작합니다.
- 역할은 4개(에이전트·답변·이미지 인식·임베딩)이고 역할마다 다른 모델·서버를 쓸 수 있습니다. 본 개발의 설정 구조와 클라우드 GPU(RunPod 등) 추가 방법은 [ARCHITECTURE.md › AI 모델 연결](docs/ARCHITECTURE.md#ai-모델-연결)에 있습니다.
- 팀 공통 모델을 바꿀 때는 `config.yaml` 변경을 PR로 올려 모두 같은 설정을 쓰게 합니다. 개인 실험은 커밋하지 않습니다.
- 임베딩 모델을 바꾸면 전체 재색인이 필요합니다.

### DB
| 하고 싶은 것 | 명령 |
|---|---|
| 시작 / 중지 | `docker compose up -d` / `docker compose stop` |
| 상태 확인 | `docker compose ps` |
| psql 접속 | `docker compose exec db psql -U voc -d voc` |
| **데이터 전부 지우고 처음부터** | `docker compose down -v` 후 `docker compose up -d` |

- 5432 포트를 이미 쓰고 있으면 `.env`의 `POSTGRES_PORT`와 `DATABASE_URL`의 포트를 함께 바꿉니다.
- 앱 시작 시 PostgreSQL에 ERD 테이블이 자동 생성되고, 빈 DB에는 데모 업체·사용자 데이터가 자동 등록됩니다.
- 기존 DB 볼륨에도 백엔드가 시작될 때 스키마를 적용합니다. Docker 초기화 SQL은 새 볼륨 생성 때 실행됩니다.

### 의존성 추가
- 백엔드 `cd backend && uv add <패키지>`, 프론트 `cd frontend && npm install <패키지>` — lock 파일까지 함께 커밋합니다.
- 다른 사람이 의존성을 바꾼 브랜치를 받으면 `uv sync` / `npm ci`를 다시 실행합니다.

---

## 4. 브랜치·커밋

| 브랜치 | 용도 |
|---|---|
| `main` | 배포용. 직접 커밋하지 않습니다 |
| `dev` | 기본 개발 브랜치 |
| 작업 브랜치 | `dev`에서 따서 작업하고 `dev`로 PR |

커밋 메시지는 `vX.XX: 요약` 형식을 씁니다 (예: `v0.03: 지식 등록 API PostgreSQL 전환`).

---

## 5. 자주 나는 문제

| 증상 | 확인할 것 |
|---|---|
| `docker compose up` 실패 | Docker Desktop이 켜져 있는지. Windows는 WSL2 설치 여부 |
| DB 포트 충돌 | `.env`의 `POSTGRES_PORT` 변경 (+ `DATABASE_URL`) |
| 모델 호출 실패 / 연결 거부 | Ollama가 켜져 있는지(`ollama list`), `config.yaml`의 주소가 `http://127.0.0.1:11434/v1`인지 |
| Windows에서 한글이 깨짐 | 파일을 UTF-8로 저장했는지, 파이썬 코드에서 `open(..., encoding="utf-8")`을 썼는지 |
| 줄바꿈 때문에 파일 전체가 변경됨 | `git config core.autocrlf false` 후 다시 clone하거나 `git add --renormalize .` |
| `npm ci` 경고: engines | Node 24로 맞추기 (`nvm use`) |
