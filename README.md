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
| [deliverables/200_분석설계/](deliverables/200_분석설계/) | 요구사항 정의서(210), 화면 정의서(230), 물리 ERD(260) |
| [deliverables/100_기획_환경구축/](deliverables/100_기획_환경구축/) | WBS, 사업 전략 제안서, 과제 주제 |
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
| LibreOffice (HWP 매뉴얼 등록 시) | `brew install --cask libreoffice` | `winget install TheDocumentFoundation.LibreOffice` |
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
# 터미널 1 — 백엔드
cd backend
uv run python -m app

# 터미널 2 — 프론트엔드
cd frontend
npm run dev
```

브라우저에서 http://localhost:3000 을 열면 누구나 같은 대문 화면이 나옵니다. 문의를 입력하면 라우팅 AI가 알맞은 업체 AI 상담원으로 연결합니다. 오른쪽 위 [로그인]에서 데모 계정을 고르면 로그인됩니다(비밀번호 없음). 관리 화면은 로그인 후 오른쪽 위 계정 동그라미를 눌러 들어갑니다.

| 역할 | 데모 계정 | 해볼 것 |
|---|---|---|
| 고객 | 김민준 외 | 대문에 "에어컨이 고장났어요" → 업체 연결 → "세탁기에 OE 가 떠요", 사진 첨부. 왼쪽 사이드바에서 업체 직접 선택·대화 기록 |
| 업체 | 정하늘 (경동 나비엥) 외 | 계정 메뉴 → 업체 설정: 사용 도구·인사 메시지 바꾸기, 지식 등록·검색 테스트, API 등록(시안), 종합 테스트(개발자 모드로 판단 이력 보기) |
| 시스템 관리자 | 시스템관리자 | 계정 메뉴 → 시스템 관리: 사용 모델 현황 그래프, 오류·감사 로그, CRM에서 '그린펫 동물병원' 승인 |

- 대문 라우팅 AI는 지금 **화면 시안용 키워드 판단**입니다(LLM 미사용). 업체 설정의 외부 API·웹 검색·선택지 제공 도구와 API 등록은 화면만 있습니다.

### AI 모드

`backend/config.yaml`의 기본값은 **`ai.mode: openai`(Ollama 대화 모델 사용)**, **`embedding.mode: openai`(Ollama `bge-m3` 임베딩)** 입니다.
Ollama가 꺼져 있으면 답변이 규칙 기반으로 대체되고 오류 로그가 남습니다. 모델 없이 화면만 확인하려면 가짜 AI 모드로 실행합니다.

```bash
cd backend

# macOS — 모델 없이 (가짜 AI)
VOC_AI_MODE=fake uv run python -m app
# macOS — 임베딩도 모델 없이 (해시 임베딩, 검색 품질 낮음)
VOC_EMBED_MODE=hash uv run python -m app

# Windows PowerShell
$env:VOC_AI_MODE="fake"; uv run python -m app
$env:VOC_EMBED_MODE="hash"; uv run python -m app
```

CPU에서 qwen3.5:4b는 답변 하나에 15~40초쯤 걸립니다. 임베딩 모드를 바꾸면 저장된 벡터와 맞지 않으므로 DB를 초기화(`docker compose down -v` → `up -d`)하고 다시 실행합니다.

### RunPod(클라우드 GPU) 모델 쓰기

DB·백엔드·프런트는 그대로 각자 PC에서 실행하고, 모델만 팀의 RunPod을 씁니다. 저장소 루트 `.env`에서 `VOC_MODEL_PROFILE`을 `local` 또는 `runpod`로 바꾸고 백엔드를 재시작합니다. RunPod 주소·토큰·모델 ID는 담당자에게 받아 `.env`에만 넣습니다(커밋 금지). 자세한 방법은 [RUNPOD.md](RUNPOD.md)를 봅니다.

- RunPod 모드에서는 채팅·이미지 분석·임베딩에 더해 **스캔 PDF 페이지의 OCR도 Pod의 GPU**에서 합니다(`POST /v1/ocr`). PDF 파싱과 DB는 그대로 각자 PC.
- 적용 여부는 백엔드 시작 로그나 `/api/health`의 `model_profile`로 확인합니다. PDF 등록 중에는 로그의 `PDF doc=… page=…` 줄에서 쪽마다 OCR·비전 시간을 볼 수 있습니다.
- RunPod 모드에서 모델 호출이 실패하면 규칙 기반 답변으로 대신하지 않고 "상담 모델 호출에 실패했습니다" 오류를 보여 줍니다. 고객 상담에서는 보낸 질문이 저장되지 않고 입력창으로 돌아갑니다.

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

- 5432 포트를 이미 쓰고 있으면(예: PC에 PostgreSQL을 따로 설치한 경우) `.env`의 `POSTGRES_PORT`를 바꿉니다. 백엔드도 이 값을 읽습니다.
- 앱 시작 시 PostgreSQL에 ERD 테이블이 자동 생성됩니다. 데이터는 저장한 그대로 유지되며, 시작할 때 데모 데이터로 되돌리지 않습니다.
- 새로 만든 빈 DB에 데모 업체·사용자를 넣으려면 `cd backend` 후 `uv run python -m app.seed`를 한 번 실행합니다. 사용자가 한 명이라도 있으면 아무것도 하지 않습니다.
- 기존 DB 볼륨에도 백엔드가 시작될 때 스키마를 적용합니다. Docker 초기화 SQL은 새 볼륨 생성 때 실행됩니다.
- 지식 벡터는 Ollama `bge-m3` 임베딩(1024차원)으로 만들고 pgvector 코사인 검색을 사용합니다. 기존 지식 청크를 새 설정으로 다시 만들려면 `cd backend && uv run python -m app.reindex`를 실행합니다.

### 매뉴얼 등록 (파일 형식·OCR)
| 형식 | 처리 |
|---|---|
| TXT · MD | 그대로 읽음 (UTF-8, CP949) |
| PDF (**RunPod 모드**) | 쪽마다 비전 모델(Qwen)이 쪽 이미지를 보고 제목·표·목록 구조까지 마크다운으로 옮김. 글자가 있는 쪽은 PDF 글자를 함께 줘 글자는 원문 그대로. 앞부분(목차) 기준으로 제목 단계를 맞추고 '장 > 절 > 항' 경로를 붙여 청크로 나눔, 긴 표는 머리글 행을 반복. 그림은 `[그림: 설명]`으로 본문에 들어가고, 그 청크에는 쪽 이미지가 붙어 상담 답변 근거에 그림으로 보임. 한 쪽에 약 5초(4쪽 동시) |
| 등록 실패 (예: 임베딩 서버 일시 오류 520) | 지식 화면의 **'다시 색인'** 버튼으로 올린 파일 그대로 다시 처리. 비전 모델 결과가 저장돼 있으면 재사용해 임베딩만 다시 함(77쪽 문서 약 24초) |
| 스캔 PDF (**RunPod 모드**) | 쪽 이미지만 비전 모델에 주고, 같은 쪽 OCR 결과에 없는 단어를 **'검토 N건'**으로 표시 → 지식 화면에서 원본 쪽 이미지와 비교해 고침(고친 단어만 다시 색인, 비전 모델은 다시 부르지 않음). 검토가 많으면 **중간 저장** 후 다음에 이어서(창을 닫아도 자동 저장), 본 쪽만 먼저 반영 가능. 표 머리글(모델이 붙인 '항목'·'내용' 등)은 검토에서 제외 |
| PDF (로컬 모드) | PyMuPDF로 글자를 읽음. 표는 표 청크, 그림은 이미지 모델 설명을 붙인 이미지 청크로 따로 저장 |
| 스캔 PDF (로컬 모드) | 글자가 없거나 깨진 페이지만 한국어 OCR(RapidOCR PP-OCRv5)로 읽음. CPU로 한 쪽에 1~2초 |
| HWP · HWPX | LibreOffice로 PDF로 바꾼 뒤 PDF와 같이 처리 (LibreOffice 설치 필요) |
| 이미지 | 업체가 쓴 설명·태그(+이미지 모델 자동 설명)로 검색 |

- **OCR 모델은 처음 OCR할 때 인터넷에서 자동으로 받습니다** (약 18MB, `backend/.venv` 안에 저장). 미리 받아 두려면 `cd backend` 후 `uv run python -c "from app.services.extractors.ppocr import engine; engine()"`. `.venv`를 지우고 다시 만들면 다시 받습니다.
- OCR 설정(켜기·해상도)은 `config.yaml`의 `pdf_ocr`. 비전 모델 등록은 `pdf_vlm` (`enabled: auto` = RunPod 모드에서만, 동시 쪽 수 `workers`, 해상도 `dpi`).
- 비전 모델로 옮긴 결과는 `data/uploads/kb/{업체}/extracted/{문서}_vlm.json`에 저장됩니다. `app.reindex`는 이 파일로 청크만 다시 만듭니다. 처음부터 다시 옮기려면 문서를 지우고 다시 올리세요.
- 등록은 백그라운드에서 진행되며, 목록의 상태가 `처리 중`(RunPod 모드는 `12/53쪽`처럼 진행 표시) → `검색 가능`/오류로 바뀝니다.
- **PC가 느리면** `config.yaml`의 `pdf_images.caption: false`로 PDF 그림 설명(비전 모델 호출)을 끄세요. 그림이 많은 PDF에서 가장 오래 걸리는 단계입니다. 그림 청크는 "PDF 안의 이미지"로만 등록되고, '청크 보기'에서 메모를 달 수 있습니다.

### 등록한 업체·지식 주고받기 (팀원에게 그대로 복사)
한 사람이 등록한 업체와 매뉴얼을 OCR·비전 모델·임베딩 없이 그대로 넘겨받습니다. **업체 설정·업체 담당자 계정·지식 문서·청크·파일(쪽 이미지·검토 목록 포함)**을 옮기고, 대화·예약·고객 계정·로그는 건드리지 않습니다.
```bash
cd backend
# 보내는 쪽: 모든 업체 → backend/data/exports/kb_all_날짜.zip
uv run python -m app.kb_export --all
# 업체 하나만: backend/data/exports/kb_company1_날짜.zip
uv run python -m app.kb_export --company "무심사"
# 받는 쪽: 없는 업체는 설정 그대로 새로 만들고, 있는 업체에는 없는 문서만 추가 (같은 제목 문서는 건너뜀)
uv run python -m app.kb_import kb_all_20261211-1500.zip
# 보내는 쪽과 똑같이 맞추기: 같은 제목 문서를 바꿔 넣고, 이미 있는 업체의 설정(인사 메시지·말투·도구 등)도 덮어씀
uv run python -m app.kb_import kb_all_20261211-1500.zip --replace
```
- 양쪽 `config.yaml`의 `embedding`(mode·model·dim)이 같아야 합니다. 다르면 가져오지 않습니다.
- 업체는 이름으로 찾습니다. 다른 업체로 넣으려면 `--company`. 받는 쪽 백엔드가 켜져 있어도 됩니다.
- zip에는 업로드 원본이 들어 있으니 팀 밖으로 공유하지 마세요.

### AS 접수 대행·안내
고객이 수리·AS를 문의하면 업체가 쓴 **AS 안내 문구**(업체 설정 › 상담 메시지)로 안내하고, 업체가 **AS 접수 API**(API 등록, 용도 'AS 접수')를 켜 두면 채팅의 [AS 접수하기] 버튼으로 접수를 대신 전달합니다. 처리 결과는 업체가 회신 주소로 알려 주면 고객 사이드바 'AS 접수'에 보입니다.
```bash
cd backend
uv run python -m app.seed --as-demo   # 기존 DB에 데모 설정 (경동 나비엥: 안내 문구 + 데모 업체 API)
```
- 접수 팝업 개인정보(이름·연락처·주소·사진)는 업체로 전달한 뒤 바로 버리고 저장하지 않습니다.
- `config.yaml`의 `as_intake.dev: true`(개발)는 http·127.0.0.1 주소와 데모 업체 API(`/api/dev/fake-vendor`)를 허용합니다. 운영은 `false`.
- 인증 키 암호화 키는 `.env`의 `VOC_SECRET_KEY` (없으면 `backend/data/secret.key`를 만들어 씀). 상세: [report/2026-12-11-as-intake.md](report/2026-12-11-as-intake.md)

### 테스트·검색 평가
```bash
cd backend
uv run pytest                        # 단위 테스트
uv run python -m evals.run_rag       # 매뉴얼 검색 평가 (DB·Ollama 필요, 개발 DB는 건드리지 않음)
```
- 검색 평가 내용과 결과 읽는 법: [backend/evals/README.md](backend/evals/README.md). 임베딩 모델·청크 크기·`rag` 설정을 바꾸면 돌려서 `min_score`를 확인합니다.

### 의존성 추가
- 백엔드 `cd backend && uv add <패키지>`, 프론트 `cd frontend && npm install <패키지>` — lock 파일까지 함께 커밋합니다.
- 다른 사람이 의존성을 바꾼 브랜치를 받으면 `uv sync` / `npm ci`를 다시 실행합니다.

### 산출물 PDF 일괄 변환 (Windows)
`deliverables` 폴더(하위 폴더 포함)의 오피스 문서(docx·doc·pptx·ppt·xlsx·xls)를 원본 옆에 PDF로 만듭니다. LibreOffice가 필요합니다(`winget install --id TheDocumentFoundation.LibreOffice -e`).
```powershell
powershell -ExecutionPolicy Bypass -File .\deliverables\doc2pdf.ps1                            # deliverables 전체
powershell -ExecutionPolicy Bypass -File .\deliverables\doc2pdf.ps1 -Root .\deliverables\400_테스트  # 특정 폴더만
powershell -ExecutionPolicy Bypass -File .\deliverables\doc2pdf.ps1 -Force                     # 최신 PDF도 다시 변환
powershell -ExecutionPolicy Bypass -File .\deliverables\doc2pdf.ps1 -NoExcelFit                # 엑셀 페이지 맞춤 끄기
```
- PDF가 원본보다 새것이면 건너뜁니다. 잠금 파일(`~$*`)과 손상된 파일은 변환하지 않고, 손상된 파일은 실패 목록에 사유와 함께 나옵니다.
- 엑셀은 내용 폭이 세로 A4를 넘는 시트만 가로 방향 + 너비 1페이지 맞춤으로 변환합니다(`deliverables/office2pdf_calc.py`). 원본 엑셀은 바꾸지 않습니다.
- 결과 PDF가 PDF 뷰어에서 열려 있으면 덮어쓰지 못해 실패로 나옵니다. 닫고 다시 실행하세요.
