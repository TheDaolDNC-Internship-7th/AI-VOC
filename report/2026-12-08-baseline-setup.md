# 2026-12-08 · 기준 프로토타입 정리 + 개발 환경 통일 (v0.01 예정)

## 체크리스트
- [x] 팀원이 추가한 파일 확인: `README.md`, `backend/`(FastAPI + uv), `frontend/`(React + Vite), `docs/PROTOTYPE.md`
- [x] 기존 정적 프로토타입 `prototype/`과 보고서 `report/2026-12-08-prototype.md` 삭제
- [x] `.gitignore`에서 `docs/CLAUDE.md` 제외 확인 (`git check-ignore`)
- [x] 줄바꿈·인코딩 통일: `.gitattributes`, `.editorconfig`, `.vscode/settings.json`, CRLF 파일 10개 → LF
- [x] 런타임 버전 고정: `backend/.python-version`(3.12), `.nvmrc`(24), `package.json` `engines`
- [x] README 개발 환경 섹션, OS별 환경변수 예시
- [x] PRD(비기능 요구사항) / ARCHITECTURE / DEV_PLAN / DEVLOG 갱신
- [x] 원격 저장소 연결: `origin` = https://github.com/TheDaolDNC-Internship-7th/AI-VOC.git (푸시는 사용자)

## 요약
- **무엇을**: 팀원 React + FastAPI 프로토타입을 기준으로 저장소를 정리하고, macOS·Windows에서 같은 환경으로 개발할 수 있게 설정 파일을 추가했다.
- **왜**: React·FastAPI가 필수 비기능 요구사항이 됐고, 팀원 OS가 섞여 있어 줄바꿈(CRLF/LF)·Python·Node 버전 차이로 diff 노이즈나 "내 PC에선 됨" 문제가 생길 수 있다.
- **어떻게**: 받은 코드 중 10개 파일이 CRLF(Windows)로 저장돼 있었다. `.gitattributes`로 저장소를 LF로 고정하고, 런타임 버전은 uv(`.python-version`)와 nvm(`.nvmrc`)이 읽는 파일로 정했다. 설치는 lock 파일 기준(`uv sync`, `npm ci`)으로 통일했다.

## 검증 결과 (macOS)
- `uv sync`: Windows용으로 만들어져 있던 `.venv`를 macOS용으로 다시 만듦 → Python 3.12.16, `uv.lock` 변경 없음.
- FastAPI TestClient로 `/api/health`, 데모 계정 목록, 고객 상담("세탁기에 OE 가 떠요" → 매뉴얼 근거 답변, "내일 오후 3시 예약" → 빈 시간 안내) 정상. 테스트 전 `backend/data`를 백업하고 끝난 뒤 되돌림.
- `npm ci && npm run build` 통과 (`package-lock.json` 변경 없음).
- Windows에서는 확인하지 못함 → 팀원 Windows PC에서 clone 후 같은 명령으로 확인 필요.

## 남은 이슈
- 테스트 프레임워크(pytest, Vitest)가 아직 없다. DEV_PLAN Phase 0-6으로 등록했다.
- 관리자 "사용 모델 현황"은 기준 프로토타입에서 그래프 형태다. 구조도로 보강할지 팀 논의가 필요하다 (PRD 화면 1).
- Node 24 고정(`engines >=24 <25`)은 경고만 띄운다. 팀원 Node 버전이 다르면 nvm(Windows는 nvm-windows 또는 fnm)으로 맞춘다.
