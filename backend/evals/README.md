# RAG 검색 평가

매뉴얼 검색이 정답 청크를 찾아오는지, `rag.min_score`를 얼마로 둘지 확인하는 스크립트.
LLM은 부르지 않고 임베딩 모델(`config.yaml`의 `embedding`)만 사용한다.

## 실행

Docker DB와 Ollama(`bge-m3`)가 떠 있어야 한다. 평가용 DB `voc_eval`을 따로 만들고 끝나면 지우므로 개발 DB는 건드리지 않는다.

```bash
# macOS
cd backend
uv run python -m evals.run_rag              # 현재 config.yaml 설정으로
uv run python -m evals.run_rag --window 0   # 앞뒤 청크 붙이기 끄고 비교
```

```powershell
# Windows (PowerShell)
cd backend
uv run python -m evals.run_rag
uv run python -m evals.run_rag --window 0
```

옵션: `--keep` (평가 DB를 지우지 않음), `--db-name 이름` (평가 DB 이름 변경).

## 구성

| 파일 | 내용 |
|---|---|
| `rag_questions.yaml` | 질문 목록. `expect`: 근거에 들어 있어야 하는 문구(모두 포함되면 통과). `expect: null`: 답이 매뉴얼에 없는 질문(기준 점수 미만이어야 통과) |
| `manuals/` | 평가 전용 매뉴얼 (`eval_companies`에서 등록) |
| `run_rag.py` | 데모 시드 + 평가 매뉴얼을 등록하고 질문별 점수·정답 청크 순위·기준 점수별 정답 수를 표로 출력 |

## 결과 읽는 법

- **정답 청크 순위**: 기대 문구가 모두 든 청크가 검색 결과 몇 등인지. `없음`인데 통과면 한 청크엔 없지만 앞뒤 청크를 붙인 근거에는 들어 있다는 뜻.
- **기준 점수별 정답 수**: 답 있는 질문은 최고점이 기준 이상이고 근거에 정답이 있어야, 답 없는 질문은 최고점이 기준 미만이어야 통과.
- 스크립트의 "추천"은 최고 점수 구간의 가운데 값이다. 구간이 한 점뿐이면 그 질문 하나에 맞춘 값일 수 있으니 그대로 쓰지 말고 표를 보고 정한다.
- 임베딩 모델, 청크 크기, `vector_weight`를 바꾸면 다시 돌려서 `min_score`를 확인한다.
