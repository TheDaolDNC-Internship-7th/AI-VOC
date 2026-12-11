# 2026-12-11 — 업체·지식 전체 주고받기 (`kb_export --all`)

브랜치: `feat/vlm-ingest`

## 체크리스트
- [x] `kb_export --all`: 모든 업체를 zip 하나로
- [x] 업체 설정·업체 담당자 계정도 내보내기
- [x] 비전 모델 결과 JSON·쪽 이미지 포함
- [x] `kb_import`: 없는 업체 새로 만들기 + 담당자 계정
- [x] 있는 업체는 설정을 두고 없는 문서만 추가, `--replace`면 설정 덮어쓰기
- [x] 비전 모델 결과 JSON 안 쪽 이미지 경로를 새 문서 id로 바꾸기
- [x] 예전 형식 1 zip 읽기
- [x] 테스트·문서

## 요약

### 무엇을
지금 DB에 등록된 업체와 업체 지식을 팀원 PC에 그대로 복사하는 명령입니다.
```bash
cd backend
uv run python -m app.kb_export --all                        # 보내는 쪽 → data/exports/kb_all_날짜.zip
uv run python -m app.kb_import kb_all_날짜.zip [--replace]   # 받는 쪽
```

### 왜
RunPod 비전 모델로 등록한 매뉴얼은 다시 등록하면 시간이 오래 걸리고 RunPod 사용량도 듭니다. 또한 업체 설정(인사 메시지·말투·도구)이 바뀐 상태를 팀원도 같이 봐야 합니다. 기존 `kb_export`는 업체 하나의 지식만 옮겼고, 업체가 받는 쪽에 없으면 실패했습니다.

### 어떻게
| 항목 | 내보내기 | 가져오기 |
|---|---|---|
| 업체 | 설정 필드(name, category, description, address, phone, email, open_time, close_time, closed_days, greeting, fallback_message, persona, tools, status) | 이름으로 찾음. 없으면 그대로 생성. 있으면 그대로 두고, `--replace`면 덮어씀 |
| 업체 담당자 | role=company 계정의 이름·이메일·전화·상태 | 같은 이메일 계정도, 같은 업체의 같은 이름 담당자도 없을 때만 생성 |
| 문서 | 등록 완료(ready) 문서, 청크·임베딩, `review_count` | 같은 제목은 건너뜀, `--replace`면 교체. id·파일 경로 새로 |
| 파일 | 원본, 청크 그림·쪽 이미지, 비전 모델 결과 JSON | `{새 문서 id}_…` 이름으로 저장. JSON 안 쪽 이미지 경로도 바꿈 |

- zip은 `manifest.json` 형식 2 `{companies: [{company, managers, docs}]}` + `files/{업체번호}-{문서번호}/`로 구성합니다.
- 형식 1(예전 업체 하나 zip)도 읽습니다. 형식 1은 업체 이름만 있어서, 받는 쪽에 그 업체가 있어야 합니다(예전과 같음).
- `--company`(가져오기)는 업체 하나짜리 zip에만 쓸 수 있습니다.
- 임베딩 설정(mode·model·dim)이 다르면 가져오지 않습니다(기존과 같음).

변경 파일:
- `backend/app/kb_export.py`
- `backend/app/kb_import.py`
- `backend/tests/test_kb_transfer.py` (신규)
- `README.md`, `docs/ARCHITECTURE.md`, `docs/DEVLOG.md`

## 검증
- `uv run pytest -q` → 49 passed (새 2개: 형식 1·2 읽기, 모르는 형식 거부)
- 왕복 확인 (실제 DB는 읽기만 함, 임시 DB `voc_import_test`와 임시 업로드 폴더로 가져온 뒤 DB 삭제):
  - 내보내기: 업체 9곳, 문서 11개(무심사 8, 샘성 1, 경동 나비엥 2), 11.9MB
  - 팀원 PC 흉내로 '샘성 전자'만 다른 인사 메시지로 미리 만들어 둠
  - 첫 가져오기:
    - 없는 업체 8곳은 생성, 담당자 9명 생성, 문서 11개 추가
    - 샘성은 설정을 유지하고 문서만 추가
    - 나머지 8곳 설정은 원본과 모두 일치
  - 청크가 가리키는 그림·쪽 이미지 파일 누락 0
  - BN81 비전 모델 결과 JSON의 쪽 이미지 경로가 모두 새 파일을 가리킴
  - 다시 가져오기: 모두 건너뜀
  - `--replace`: 업체 9곳 설정 덮어씀(샘성 인사 메시지가 원본과 같아짐), 문서 교체 후 옛 파일이 남지 않음(파일 92개 = 새 문서 파일 수)

## 남은 점
- 업체 담당자 계정은 이메일, 또는 같은 업체의 같은 이름으로 같은 사람인지 판단합니다.
- 고객 계정·대화·예약은 옮기지 않습니다.
