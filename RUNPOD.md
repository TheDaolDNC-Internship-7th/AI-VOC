# 팀원용 AI VOC RunPod 사용 방법

각자 기존처럼 **자기 PC에서 DB·백엔드·프런트**를 실행합니다. RunPod 모드에서는 각 PC의 백엔드가 같은 모델 API에 접속합니다. 화면은 각자 `http://localhost:3000`에서 열면 됩니다.

## 처음 한 번

Pod 담당자가 실행 확인을 마친 뒤 전달하는 **모델 연결 설정**을 저장소 루트의 개인 `.env`에 추가합니다. DB 설정은 기존대로 둡니다.

```dotenv
VOC_MODEL_PROFILE=runpod
RUNPOD_BASE_URL=https://담당자가-준-모델-주소/v1
RUNPOD_API_KEY=담당자가-준-모델-토큰
RUNPOD_CHAT_MODEL=담당자가-준-모델-ID
RUNPOD_VISION_MODEL=
```

위 주소와 토큰은 예시입니다. 실제 값은 담당자가 전달합니다. 비전 모델이 따로 있으면 담당자가 제공하는 ID를 사용하고, 비워두면 채팅과 같은 모델을 사용합니다. `.env`와 토큰은 커밋하지 않습니다.

## 테스트할 때

담당자가 Pod와 모델 API를 켰다는 안내를 받으면, 각자 평소대로 시작합니다. DB가 꺼져 있으면 먼저 기존 방식으로 켭니다.

```bash
# 백엔드 터미널
cd backend
uv run python -m app
```

```bash
# 프런트 터미널 (저장소 루트에서)
cd frontend
npm run dev
```

자기 브라우저의 `http://localhost:3000`에서 매뉴얼 등록과 상담을 테스트합니다. 채팅·이미지 분석·임베딩과 스캔 페이지의 한국어 PP-OCRv5는 RunPod를 사용합니다. PDF 파싱과 DB는 각자 PC에서 동작합니다. 백엔드는 OCR이 필요한 페이지를 같은 API의 `POST /v1/ocr`에 PNG로 전송합니다. 로컬 프로필에서는 기존 CPU RapidOCR을 사용합니다. 백엔드 로그의 `PDF doc=… page=…`에서 페이지별 OCR·비전 호출 시간(초)을 확인할 수 있습니다. RunPod 서버에는 채팅·비전 모델과 **같은 `bge-m3` 임베딩 모델**이 제공되어야 합니다. 기존과 동일한 임베딩 가중치를 사용하면 로컬과 전환할 때 재색인할 필요가 없습니다.

## 로컬 ↔ RunPod 전환

연결 설정을 한 번 받은 뒤에는 `.env`의 **`VOC_MODEL_PROFILE` 한 줄**을 `local` 또는 `runpod`로 바꾸고 백엔드만 재시작합니다. 모델 ID나 주소가 변경된 경우에만 전달받은 새 값을 넣습니다.

### Pod의 OCR 서비스

`/workspace/voc/ocr_server.py`는 127.0.0.1:8001에서 동작하며, 기존 8000번 게이트웨이가 인증된 `POST /v1/ocr` 요청을 전달합니다. 독립 포트를 공개할 필요는 없습니다. 재시작 시 `/workspace/voc/start.sh`가 OCR도 실행합니다.

서버 소스는 `infra/runpod/ocr_server.py`, 공통 모델 설정은 `backend/app/services/extractors/ppocr.py`입니다. 배포 시 두 파일을 Pod의 `/workspace/voc/`에 함께 놓습니다. 현재 Pod에는 별도 가상환경에 RapidOCR 3.10.1 및 onnxruntime-gpu 1.23.2를 설치했습니다. `start-ocr.sh`가 CUDA 12 계열 라이브러리 경로를 설정하며 검출기와 인식기가 모두 CUDA를 사용할 때만 요청을 받습니다. Web Terminal에서 `tail -n 20 /workspace/voc/ocr.log`로 기동 및 호출 상태를 확인할 수 있습니다.

> 8000번 게이트웨이와 `start.sh`·`start-ocr.sh`는 지금 Pod에만 있고 저장소에는 없습니다. Pod를 새로 만들 때는 담당자에게 받아야 합니다.
