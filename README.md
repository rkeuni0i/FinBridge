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
| 본인 확인과 조회(입금자, 잔액, 거래내역, 이체 한도, 대출) ([구조도](docs/structure/구조도_상세.png), [기획안](docs/task_plan.md)) | 동작 (가상 데이터) |
| 이체 한도 낮추기 (올리기는 영업점·앱 안내) | 동작 (가상 데이터) |
| 은행 6곳의 전화 업무 안내 ([업무표](docs/bank_phone_tasks.md)) | 동작 (공식 안내에서 확인한 것만) |
| 상담원 상담 (고객 페이지에서 넘어온 상담을 상담원 페이지에서 받아 채팅으로 답장, 앞선 상담 정리·추천 답변·관련 자료 표시, AI가 할 수 있는 새 문의는 AI에게 맡기기) | 동작 (전화 연결과 상담원 로그인은 없음) |
| 보험·증권 연결 | 계획 ([할 일](docs/todo.md)) |
| 전화 상담(speech to speech) | 시험판 동작(음성 상담, 상담원 통화) |

일정과 통과 기준은 [개발 계획](docs/dev_plan.md), 결과와 결정은 [작업 기록](WORKLOG.md)에 있다.

## 실행

[uv](https://docs.astral.sh/uv/)가 필요하다. 환경 변수 `GEMINI_API_KEY`(판단)와 `OPENROUTER_API_KEY`(답변)를 쓴다. 답변 모델은 OpenRouter의 Gemini 3.8 Flash다. Google Cloud로 부르려면 `GOOGLE_CLOUD_PROJECT`와 로그인을 준비하고 `--gemini-api vertex`를 붙인다.

파이썬 3.11 이상을 권한다. 3.10에서도 돌지만 `filelock`과 `transformers`의 보안 수정판이 3.11부터 나온다.

은행 문서, 상담 기록, 가상 고객은 PostgreSQL에 저장한다. [PostgreSQL 17](https://www.postgresql.org/download/windows/)을 먼저 설치한다. `db_setup.py`는 설치할 때 정한 관리자 비밀번호를 한 번 묻고, 이 프로그램만 쓰는 계정을 만들어 접속 정보를 `data/rebuild/db.json`(저장소 제외)에 둔다.

```powershell
uv sync --python 3.12
uv run python rebuild/db_setup.py           # DB 준비 (처음 한 번)
uv run python docs/fraud_sources/fetch.py   # 공식 자료 본문을 받아 DB에 넣기 (근거 검사에 필요)
uv run python docs/loan_sources/fetch.py    # 은행 대출 문서를 받아 DB에 넣기 (대출 답변에 필요)
uv run python rebuild/core/names.py         # 이름 가리기 모델 받기 (저장소에 없음, 14.7MB)
uv run python rebuild/app/agent.py          # 고객 페이지 http://127.0.0.1:8766, 상담원 페이지 http://127.0.0.1:8766/staff
uv run python rebuild/core/agent_kb.py      # 담당별 지식베이스 검사
uv run python rebuild/core/fraud_check.py   # 사기 확인 단계의 문장과 근거 검사
uv run python rebuild/core/fixed.py         # 대출 고정 답의 근거 검사
uv run python docs/structure/make.py        # 구조도 다시 그리기
uv run python rebuild/data_page.py          # DB에 저장된 자료를 보는 화면 만들기
uv run pytest                               # 시험은 DB 안에 따로 만든 곳에 쓰고 끝나면 지운다
```

## 보안

- **음성 상담(시험):** `--voice 8776`을 붙이면 고객 페이지에 마이크 버튼이 나온다. Gemini Live 1(OpenRouter, `OPENROUTER_API_KEY` 필요)이 고객의 말을 듣고, 글 상담과 같은 답을 읽어 준다. 상담원이 상담을 받은 뒤 마이크 버튼을 누르면 고객과 직접 통화한다. 두 사람의 목소리는 가리지 않은 채 OpenRouter를 거쳐 구글로 보내지므로 실제 개인정보를 말하지 않는다. 휴대폰에서는 아래 '휴대폰 데모'로 쓴다.
- **휴대폰 데모:** 상담원 페이지의 '휴대폰 연결' → '외부 주소 열기'를 누르고 QR을 휴대폰으로 찍는다. 고객 페이지만 임시 https 주소로 열리고(접속 키 필요), 닫거나 2시간이 지나면 없어진다. `cloudflared`가 이 PC에 있어야 하고, 대화와 목소리가 Cloudflare를 거친다.
- **사진으로 묻기(시험):** 고객 페이지의 카메라 버튼으로 받은 문자나 화면 사진을 올리면 글을 읽어 주고, 고객이 확인하면 상담으로 보낸다. 사진은 저장하지 않지만 가리지 않은 채 구글로 보내진다.
- **답변 모델 비교:** `rebuild/eval/model_compare.py run|speed|score`. 답변 모델은 `rebuild/kb/models.yaml`의 `answer`(글)와 `answer_voice`(음성)에서 바꾼다.
- **시연용이다. 인터넷에 열지 않는다.** 서버는 127.0.0.1에만 열리고 다른 주소로 온 요청은 거절한다. `--phone 8770`을 붙이면 같은 와이파이의 휴대폰에서 고객 페이지만 열 수 있다. 접속 키(`data/rebuild/phone_key.txt`)가 있어야 하고 상담원 페이지와 상담 기록은 열리지 않는다. 암호화되지 않는 http이므로 가상 데이터로만 쓴다. 상담원 로그인이 없어, 이 서버에 닿을 수 있는 사람은 누구나 상담 기록을 볼 수 있다.
- 키는 환경 변수로만 읽는다. 저장소에는 키, DB 접속 정보, 상담 기록, 모델 파일이 없다.
- 고객 말은 번호·이름·상세 주소를 가린 뒤에 AI 모델과 기록으로 간다. 성 없이 말한 이름처럼 놓치는 경우가 있다.
- `rebuild/bank/virtual_bank.yaml`의 고객·계좌·비밀번호는 모두 지어낸 값이다.

## 구조

| 경로 | 내용 |
| --- | --- |
| `rebuild/app/` | 서버, 고객 페이지(`customer.html`), 상담원 페이지(`staff.html`), 상담원 추천 답변(`assist.py`) |
| `rebuild/core/` | 입력 보호, 상위 판단, 담당별 지식베이스 읽기, 대화 기록, 실시간 상담함(`live.py`), DB 연결과 표(`db.py`) |
| `rebuild/kb/` | 판단 기준과 담당별 지식베이스 |
| `rebuild/bank/` | 가상 은행 자료 (모두 만들어 낸 값) |
| `rebuild/eval/` | 모델 호출과 성능 재기 |
| `src/finbridge/security/pii.py` | 개인정보 가림 규칙. 규칙이 놓친 이름은 `rebuild/core/names.py`가 찾는다 |
| `docs/fraud_sources/`, `docs/laws/` | 지식베이스의 근거 자료 목록과 법령 조문 |
| `tests/` | 자동 시험 |

지금 쓰지 않는 예전 코드와 문서는 저장소에 넣지 않았다. 작업 기록에 나오는 일부 파일과 링크는 그래서 열리지 않는다.

## 데이터

성능을 잴 때 AI Hub(aihub.or.kr)의 「금융분야 고객상담 데이터」를 사용했다. 원본, 가공 데이터, 상담 문장은 이 저장소에 포함하지 않는다.
