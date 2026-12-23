# FinBridge AI

은행 상담 AI 에이전트. 상위 에이전트가 고객의 말을 듣고 담당(사기·대출·카드·일반)과 긴급도를 정하면, 담당 에이전트가 공식 자료로 만든 지식베이스 안에서만 답한다. 사람이 필요하면 상담원 연결로 안내한다.

교육용 프로젝트이며 실제 은행 시스템과 연결되어 있지 않다.

![지금 동작하는 구조](docs/structure/구조도.png)

모든 단계를 담은 그림은 [자세한 구조도](docs/structure/구조도_상세.png)에 있다.

## 진행 상황

| 부분 | 상태 |
| --- | --- |
| 입력 보호(개인정보 가림), 상위 판단, 대화 상태와 기록 | 동작 |
| 사기 지식베이스와 답변 | 동작 |
| 대출 질문 답변 | 동작 (고른 은행의 공식 문서에서 검색, `docs/loan_sources/fetch.py`로 문서를 먼저 받아야 함) |
| 카드·일반 지식베이스 | 준비 중 (담당 판단만 동작) |
| 본인 확인과 조회(입금자, 잔액, 거래내역, 이체 한도, 대출) ([구조도](docs/structure/구조도_제안.png), [기획안](docs/task_plan.md)) | 동작 (가상 데이터) |
| 이체 한도 낮추기 (올리기는 영업점·앱 안내) | 동작 (가상 데이터) |
| 은행 6곳의 전화 업무 안내 ([업무표](docs/bank_phone_tasks.md)) | 동작 (공식 안내에서 확인한 것만) |
| 상담원 인계 (연결 까닭, 남은 질문, 안내한 내용을 관리자 화면에 표시) | 동작 (실제 전화 연결은 없음) |
| 보험·증권 연결 | 계획 ([할 일](docs/todo.md)) |
| 전화 상담(speech to speech) | 구현 전 |

일정과 통과 기준은 [개발 계획](docs/dev_plan.md), 결과와 결정은 [작업 기록](WORKLOG.md)에 있다.

## 실행

[uv](https://docs.astral.sh/uv/)가 필요하다. 환경 변수 `GEMINI_API_KEY`, `GOOGLE_CLOUD_PROJECT`와 Google Cloud 로그인을 쓴다.

```powershell
uv sync
uv run python docs/fraud_sources/fetch.py   # 공식 자료 본문 받기 (저장소에 없음, 근거 검사에 필요)
uv run python docs/loan_sources/fetch.py    # 은행 대출 문서 받기 (저장소에 없음, 대출 답변에 필요)
uv run python rebuild/app/agent.py          # 시험 화면 http://127.0.0.1:8766
uv run python rebuild/core/agent_kb.py      # 담당별 지식베이스 검사
uv run python rebuild/core/fraud_check.py   # 사기 확인 단계의 문장과 근거 검사
uv run python rebuild/core/fixed.py         # 대출 고정 답의 근거 검사
uv run python docs/structure/make.py        # 구조도 다시 그리기
uv run pytest
```

## 구조

| 경로 | 내용 |
| --- | --- |
| `rebuild/app/` | 시험 화면과 서버 |
| `rebuild/core/` | 입력 보호, 상위 판단, 담당별 지식베이스 읽기, 대화 기록 |
| `rebuild/kb/` | 판단 기준과 담당별 지식베이스 |
| `rebuild/bank/` | 가상 은행 자료 (모두 만들어 낸 값) |
| `rebuild/eval/` | 모델 호출과 성능 재기 |
| `src/finbridge/security/pii.py` | 개인정보 가림 |
| `docs/fraud_sources/`, `docs/laws/` | 지식베이스의 근거 자료 목록과 법령 조문 |
| `tests/` | 자동 시험 |

지금 쓰지 않는 예전 코드와 문서는 저장소에 넣지 않았다. 작업 기록에 나오는 일부 파일과 링크는 그래서 열리지 않는다.

## 데이터

성능을 잴 때 AI Hub(aihub.or.kr)의 「금융분야 고객상담 데이터」를 사용했다. 원본, 가공 데이터, 상담 문장은 이 저장소에 포함하지 않는다.
