"""업무 처리: 업무 판단 → 은행 규칙(전화로 되는지) → 본인 확인 → 규칙 검사 → 조회·변경 → 결과 문장. 계획은 docs/task_plan.md.

모델은 judge()에서 업무 이름을 고를 때만 쓴다. 나머지는 모두 정해진 규칙이다.
돌려주는 Result의 reply는 고객 화면에만 쓰고, 모델에 보내는 앞 대화와 기록에는 safe를 쓴다.
"""
import json
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "eval"), str(ROOT / "bank"), str(ROOT / "core")]
import a2ui  # noqa: E402
import attempts  # noqa: E402
import decision_top4  # noqa: E402
import fixed  # noqa: E402
import judge as judge_mod  # noqa: E402

MAX_FAILS = 3          # 상담 전체에서 본인 확인을 틀릴 수 있는 횟수
VERIFIED_SECONDS = 600  # 본인 확인이 유지되는 시간
SHOW = 3               # 한 번에 안내하는 입금·거래 건수
EXTRA: dict = {}       # 업무 목록 밖의 조회(사기 담당의 확인 단계): 이름 → (설정, 처리 함수). fraud_check.py가 채운다


@dataclass
class Work:
    """상담 하나의 업무 상태. 서버 메모리에만 있고 기록하지 않는다."""
    bank: str = ""                     # banks.yaml의 은행. 어느 은행 규칙으로 안내할지
    task: str | None = None
    stage: str | None = None          # None | "정보" | "비밀번호"(전용 입력창) | "계좌" | "금액" | "동의"(대화)
    account: str | int | None = None  # 한도를 바꿀 계좌번호, 또는 고른 대출의 자리
    offer: tuple | None = None        # 고객에게 읽어 준 (계좌번호, 금액). 이 값으로만 바꾼다
    hint: dict = field(default_factory=dict)
    customer: str | None = None       # 본인 확인을 마친 고객 id
    verified_until: float = 0.0
    pending: tuple | None = None      # 비밀번호를 기다리는 (계좌번호, 이름, 생년월일)
    fails: int = 0
    unsure: int = 0                   # 사기 확인 단계에서 분명하지 않은 대답을 들은 횟수
    ask: dict | None = None           # 대출 답에서 고객에게 물어본 것(받은 때, 종류, 상품). cases.py가 읽는다
    fee: dict | None = None           # 마지막으로 답한 중도상환수수료의 받은 때와 대출 종류. 다시 묻지 않으려고 둔다
    told: set = field(default_factory=set)   # 이 상담에서 이미 고정 답을 말한 대표 질문. 다시 물으면 문서에서 찾아 자세히 답한다

    def stop(self) -> None:
        self.task = self.stage = self.pending = self.account = self.offer = None
        self.hint, self.unsure = {}, 0

    def verified(self) -> bool:
        return self.customer is not None and time.time() < self.verified_until

    def view(self) -> dict:
        """화면에 보여 줄 상태. 번호와 고객 id는 넣지 않는다."""
        return {"업무": info(self.task)["name"] if self.task else None, "입력창": self.stage, "은행": rules(self.bank)["name"],
                "본인 확인": self.verified(), "틀린 횟수": self.fails}


@dataclass
class Result:
    reply: str
    safe: str | None = None      # 모델과 기록에 남길 말. 없으면 reply에 개인정보가 없다는 뜻
    action: str = "업무"          # 업무 | 안내 | 상담원
    facts: list = field(default_factory=list)   # 정해진 문장의 근거로 보여 줄 사실
    view: dict | None = None     # 화면에 보여 줄 조각(A2UI). 기록하지 않는다
    why: str | None = None       # 상담원에게 넘기는 까닭(상담원이 볼 말). 이름·번호·금액을 넣지 않는다

    @property
    def record(self) -> str:
        return self.safe or self.reply


@lru_cache
def cfg() -> dict:
    return yaml.safe_load((ROOT / "kb" / "tasks.yaml").read_text(encoding="utf-8"))


@lru_cache
def banks() -> dict:
    return yaml.safe_load((ROOT / "kb" / "banks.yaml").read_text(encoding="utf-8"))


def info(name: str) -> dict:
    return EXTRA[name][0] if name in EXTRA else cfg()["tasks"][name]


def rules(bank_id: str) -> dict:
    return banks()["banks"][bank_id or banks()["default"]]


def case(bank_id: str, name: str) -> dict:
    """그 은행에서 이 업무를 전화로 할 수 있는지. 적혀 있지 않으면 확인하지 못한 것이다."""
    return next((c for c in rules(bank_id)["cases"] if name in c.get("tasks", ())), {"how": "확인 못 함"})


# ---------------------------------------------------------------- 업무 판단 (모델)
def options(category: str) -> dict:
    """그 담당의 업무만 선택지로 쓴다."""
    c = cfg()
    return {k: v for k, v in c["options"].items() if k == "none" or c["tasks"][k].get("cat", "일반") == category}


def request(text: str, history: list[dict], working: bool, category: str = "일반") -> dict:
    c = cfg()
    inp = json.dumps({"앞 대화": [f"{h['role']}: {h['text']}" for h in history[-6:]], "지금 고객 말": text}, ensure_ascii=False, indent=1) if history else text
    return {"model": judge_mod.models()["judge"]["model"], "input": inp, "questions": {"task": {
        "type": "choice", "instructions": c["question"] + (" `지금 고객 말`을 판단한다. `앞 대화`는 뜻을 이해하는 데만 쓴다." if history else ""),
        "criteria": {**options(category), **({"cancel": c["cancel"]} if working else {})}},
        **({"fixed": {**(f := fixed.question()), "instructions": f["instructions"] + (" `앞 대화`는 뜻을 이해하는 데만 쓴다." if history else "")}, "mine": fixed.cfg()["mine"]} if category == fixed.AGENT and not working else {})}}


def judge(text: str, history: list[dict], working: bool = False, api: str | None = None, waits: tuple = judge_mod.LIVE_WAITS, category: str = "일반") -> dict:
    """업무 이름을 고른다. 확률이 기준보다 낮거나 모델이 실패하면 none이다."""
    body = request(text, history, working, category)
    try:
        r = decision_top4.send(body, api=api or judge_mod.models()["judge"]["api"], waits=waits)
        a = r["response"]["answers"]["task"]
    except (RuntimeError, OSError, KeyError) as e:
        return {"업무": "none", "확률": {}, "모델": body["model"], "초": 0.0, "입력": 0, "출력": 0, "실패": str(e)[:200], "request": body, "대표 질문": None}
    p = a.get("probabilities") or {}
    name = a["choice"] if p.get(a["choice"], 0.0) >= cfg()["threshold"] else "none"
    return {"업무": name, "확률": p, "모델": body["model"], "초": r["초"], "입력": (r["response"].get("usage") or {}).get("total_input_tokens"), "출력": 0, "request": body,
            "상황": ((r["response"]["answers"].get("mine") or {}).get("probabilities") or {}).get("mine", 0.0),
            "대표 질문": fixed.pick(r["response"]["answers"].get("fixed"))}


# ---------------------------------------------------------------- 조건 읽기 (규칙)
NUM = {c: i for i, c in enumerate("영일이삼사오육칠팔구")}
UNIT = {"십": 10, "백": 100, "천": 1000}
D = "[\\d,일이삼사오육칠팔구십백천]"
N = rf"{D}+(?:(?<=[십백천])\s+{D}+)*"      # '2백', '삼백 오십'. '이 50만 원'의 '이'는 붙이지 않는다
EOK = re.compile(rf"({N})\s*억\s*(?:({N})\s*만)?")
MAN = re.compile(rf"({N})\s*만\s*(?:({N})\s*)?(원|으로|까지|이요|요|정도|$)")
WON = re.compile(rf"({N})\s*원")
BARE = re.compile(rf"(^|[^\s\d,일이삼사오육칠팔구십백천])(이?)(^|\s+)만(?=\s*(?:{D}|원))")   # '어제 만오천 원', '돈이 만 원'처럼 앞에 숫자가 없는 만은 1만이다


def _number(s: str) -> int:
    """'50', '1,200', '오십', '2백', '백이십' → 정수(만 아래 자리). 읽을 수 없으면 0."""
    total = n = 0
    for t in re.findall(r"\d+|\D", re.sub(r"[,\s]", "", s)):
        if t in UNIT:
            total, n = total + (n or 1) * UNIT[t], 0
        elif n:
            return 0   # '이 삼'처럼 자릿수 없이 이어진 숫자
        else:
            n = int(t) if t.isdigit() else NUM[t]
    return total + n


def read_amount(text: str) -> int | None:
    """금액을 읽는다. 확실하지 않으면 None이고, 그때는 고객에게 다시 묻는다."""
    text = re.sub(r"\d{1,2}\s*월\s*\d{1,2}\s*일|\d{1,3}\s*일\s*(?:전|에)?", " ", text)   # 날짜와 '1일 한도'
    text = BARE.sub(r"\1\2\3 1만", text)
    found = set()
    for m in EOK.finditer(text):
        found.add(_number(m[1]) * 10**8 + (_number(m[2]) * 10**4 if m[2] else 0))
    rest = EOK.sub(" ", text)
    for m in MAN.finditer(rest):
        if m[3] != "원" and len(m[1]) == 1 and m[1] in NUM:
            continue   # '이만 끊을게요'
        found.add(_number(m[1]) * 10**4 + (_number(m[2]) if m[2] else 0))
    for m in WON.finditer(MAN.sub(" ", rest)):
        found.add(_number(m[1]))
    found.discard(0)
    return found.pop() if len(found) == 1 else None   # 금액이 둘 이상이면('100만 원에서 300만 원') 읽지 않는다


def read_hint(text: str, today: date | None = None) -> dict:
    """고객 말에서 날짜와 금액을 읽는다. 못 읽은 것은 넣지 않는다."""
    today, out = today or date.today(), {}
    if amount := read_amount(text):
        out["amount"] = amount
    if m := re.search(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일", text):
        try:
            d = date(today.year, int(m[1]), int(m[2]))
            out["date"] = d if d <= today else d.replace(year=today.year - 1)
        except ValueError:
            pass
    elif m := re.search(r"(\d{1,3})\s*일\s*전", text):
        out["date"] = today - timedelta(days=int(m[1]))
    else:
        for word, n in (("그저께", 2), ("그제", 2), ("어제", 1), ("어저께", 1), ("오늘", 0)):
            if word in text and not (word == "그제" and "엊그제" in text):
                out["date"] = today - timedelta(days=n)
                break
    return out


# ---------------------------------------------------------------- 규칙과 처리
def blocked(state, change: bool = True) -> str | None:
    """상담 중 사기 의심이 있었으면 처리하지 않는다. 예방 질문만 한 '사기(잠깐)'은 막지 않는다.
    본인 거래인지 확인하는 중이면 조회(change=False)만 할 수 있다."""
    return "상담 중 사기 의심" if "사기" in state.visited else "본인 거래인지 확인하는 중" if change and state.checking else None


def human(work: Work, say: str, why: str) -> Result:
    """say: 고객에게 하는 말, why: 상담원에게 남기는 까닭."""
    work.stop()
    return Result(f"{say} 상담원에게 연결해 드리겠습니다.", action="상담원", why=why)


def app_card(bank_id: str, name: str) -> dict | None:
    """그 업무를 은행 앱에서 하도록 앱을 여는 화면. 앱으로 된다고 공식 안내에서 확인한 은행만 있다."""
    b, c = rules(bank_id), case(bank_id, name)
    if not c.get("app") or not b.get("app"):
        return None
    v = a2ui.View()
    return v.done(v.card(v.text(f"{b['name']} {c['case']}", "title"), v.text(c["app"]), v.app_link(**b["app"]),
                         v.text("앱 스토어의 공식 앱 화면이 열립니다. 앱이 있으면 거기서 '열기'를 누르고, 앱 안에서 이체 한도 메뉴를 찾아 주세요.", "caption")))


def guide(work: Work, name: str, head: str = "", brief: bool = False) -> Result:
    """직접 처리하지 않는 업무. 은행 규칙표에 적힌 것만 말하고, 확인하지 못한 것은 상담원에게 넘긴다.
    brief: 방법은 고정 답이 이미 말했으므로 전화번호와 상담원 연결만 말한다."""
    b, c, what = rules(work.bank), case(work.bank, name), cfg()["tasks"][name]["name"]
    work.stop()
    old = f" {b['caution']}" if b.get("caution") and c.get("src") == "terms" else ""
    if c["how"] == "방문·앱":
        return Result(f"{head}{josa(what, '은', '는')} 전화로 처리해 드릴 수 없는 업무입니다. {c['guide']}{old} 다른 도움이 필요하시면 말씀해 주세요.", action="안내", view=app_card(work.bank, name))
    if c["how"] == "전화":
        ars = " ".join(x for x in ((f"전화번호는 {c['path']}입니다." if re.fullmatch(r"\d{4}-\d{4}(, \d{4}-\d{4})*", c["path"]) else f"ARS 메뉴는 '{c['path']}'입니다.") if c.get("path") else "", f"이용 시간은 {c['hours']}입니다." if c.get("hours") else "") if x)
        return Result((f"{head}{'' if brief else c.get('say') or josa(what, '은', '는') + ' 전화로 처리할 수 있는 업무입니다.'}{old} {ars + ' ' if ars else ''}이어서 처리해 드릴 상담원에게 연결해 드리겠습니다."
                       + (f" 상담원 상담 시간은 {b['agent']}입니다." if b.get("agent") else "")).strip(), action="상담원", why=f"상담원이 처리할 업무: {what}")
    return Result(f"{head}{josa(what, '을', '를')} 전화로 할 수 있는지는 {b['name']} 공식 안내에서 확인하지 못했습니다. 잘못 안내해 드리지 않도록 상담원에게 연결해 드리겠습니다.", action="상담원", why=f"전화로 할 수 있는지 공식 안내에서 확인하지 못한 업무: {what}")


def josa(word: str, with_final: str, without: str) -> str:
    return word + (with_final if (ord(word[-1]) - 0xAC00) % 28 else without)


def start(work: Work, state, name: str, text: str, bank) -> Result:
    work.stop()
    if stop := blocked(state, info(name)["kind"] != "조회"):
        return human(work, "안전한 처리를 위해 이 업무는 직접 진행하지 않고,", f"{stop}: {info(name)['name']} 업무를 진행하지 않음")
    if not cfg()["tasks"][name].get("ready") or case(work.bank, name)["how"] != "전화":
        return guide(work, name)
    if work.fails >= MAX_FAILS:
        return human(work, "본인 확인을 마치지 못해 직접 처리할 수 없습니다.", f"본인 확인을 마치지 못함: {info(name)['name']}")
    work.task, work.hint = name, read_hint(text)
    if name == "loan_check":
        if stop := _loan_items(work, text):   # 전화 조회에 없는 항목이면 본인 확인을 시키기 전에 알려 준다
            return stop
    if work.verified():
        return _run(work, state, bank)
    return _ask_identity(work)


def _ask_identity(work: Work) -> Result:
    work.stage = "정보"
    return Result(f"{info(work.task)['ask']}하려면 먼저 본인 확인이 필요합니다. 아래 본인 확인 창에 계좌번호, 이름, 생년월일을 입력해 주세요. 대화창에는 번호를 적지 않으셔도 됩니다.")


def remind(work: Work, text: str) -> Result:
    """기다리는 중에 온, 알아듣지 못한 말. 날짜나 금액을 말했으면 조건에 더하고 다시 묻는다."""
    if work.stage in TALK:
        return Result({"대출": "어느 대출을 확인해 드릴지 '첫 번째'처럼 순서나 대출받은 날짜, 금액으로 말씀해 주세요.",
                       "항목": f"{', '.join(case(work.bank, 'loan_check').get('items', []))} 중에서 확인하실 것을 말씀해 주세요.",
                       "계좌": "어느 계좌의 한도를 낮출지 계좌 이름을 말씀해 주세요.",
                       "금액": "1일 한도를 얼마로 낮출지 '100만 원'처럼 금액을 말씀해 주세요.",
                       "동의": "변경하시려면 '네', 그만두시려면 '아니요'라고 말씀해 주세요. 아직 변경하지 않았습니다."}[work.stage])
    work.hint.update(read_hint(text))
    what = "계좌 비밀번호 4자리를" if work.stage == "비밀번호" else "계좌번호, 이름, 생년월일을"
    return Result(f"본인 확인을 마치면 바로 진행해 드리겠습니다. 아래 본인 확인 창에 {what} 입력해 주세요. 비밀번호는 대화창에 적지 마세요. 원하지 않으시면 그만하겠다고 말씀해 주세요.")


PIN_TALK = re.compile(r"\d(?:[\s-]?\d){3,}(?!\s*(?:원|만|[\d-]))")


def hide(work: Work, text: str) -> str:
    """본인 확인을 기다리는 동안 대화창에 친 4자리 이상 숫자는 비밀번호나 생년월일일 수 있어 모델에 보내기 전에 가린다."""
    return PIN_TALK.sub("[번호]", text) if work.stage in ("정보", "비밀번호") else text


def cancel(work: Work) -> Result:
    work.stop()
    return Result("네, 진행하지 않겠습니다. 다른 도움이 필요하시면 말씀해 주세요.")


def verify(work: Work, state, bank, account: str = "", name: str = "", birth: str = "", pin: str = "") -> Result:
    """번호 전용 입력창에서 온 값. 값은 비교에만 쓰고 어디에도 남기지 않는다.

    앞 단계가 틀려도 비밀번호까지 받은 뒤 한 번에 판정하고, 무엇이 틀렸는지 알려 주지 않는다.
    """
    if work.stage not in ("정보", "비밀번호"):
        raise ValueError("진행 중인 본인 확인이 없음")
    if work.stage == "정보":
        if not name.strip() or len(digits(account)) < 10 or len(digits(birth)) != 6:
            return Result("계좌번호, 이름, 생년월일 6자리를 모두 입력해 주세요.")
        work.stage, work.pending = "비밀번호", (digits(account), name.strip(), digits(birth))
        return Result("이어서 계좌 비밀번호 4자리를 아래 창에 입력해 주세요. 비밀번호는 상담원과 AI에게 보이지 않습니다.")
    if not re.fullmatch(r"\d{4}", pin):
        return Result("계좌 비밀번호 숫자 4자리를 입력해 주세요.")
    number, who, born = work.pending
    owner = bank.owner(number)
    subject = f"고객:{owner}" if owner else f"번호:{number}"   # 없는 계좌도 똑같이 세어, 있는 계좌인지 드러나지 않게 한다
    if not attempts.take(subject):
        return human(work, LOCKED, "본인 확인을 여러 번 틀려 잠시 막힘")
    if not bank.check(number, who, born, pin):
        work.fails += 1
        if attempts.locked(subject):
            return human(work, LOCKED, "본인 확인을 여러 번 틀려 잠시 막힘")
        if work.fails >= MAX_FAILS:
            return human(work, "본인 확인을 마치지 못했습니다. 안전을 위해", "본인 확인을 마치지 못함")
        work.stage, work.pending = "정보", None
        return Result("입력하신 정보가 확인되지 않습니다. 계좌번호부터 다시 입력해 주세요. "
                      f"{MAX_FAILS}번 틀리면 {attempts.LOCK_SECONDS // 60}분 동안 본인 확인을 하실 수 없습니다. 이 상담에서 {work.fails}번 틀리셨습니다.")
    attempts.clear(subject)
    work.customer, work.verified_until, work.pending = owner, time.time() + VERIFIED_SECONDS, None
    return _run(work, state, bank, "본인 확인을 마쳤습니다.")


LOCKED = f"본인 확인을 {MAX_FAILS}번 틀려 {attempts.LOCK_SECONDS // 60}분 동안 직접 처리해 드릴 수 없습니다."


def digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def _run(work: Work, state, bank, head: str = "네, 확인했습니다.") -> Result:
    """처리 바로 앞에서 규칙을 다시 검사한다."""
    if stop := blocked(state, info(work.task)["kind"] not in ("조회", "확인")):
        return human(work, "안전한 처리를 위해 이 업무는 직접 진행하지 않고,", f"{stop}: {info(work.task)['name']} 업무를 진행하지 않음")
    if not work.verified():
        return _ask_identity(work)
    return {"deposit_sender": _deposits, "balance": _balance, "history": _history, "limit_check": _limits, "limit_lower": _limit, "loan_check": _loan, **{k: f for k, (_, f) in EXTRA.items()}}[work.task](work, bank, head)


def _deposits(work: Work, bank, head: str) -> Result:
    rows, hint = bank.deposits(work.customer), work.hint
    work.stop()
    if not rows:
        return Result(head + " 최근 들어온 입금 내역이 없습니다.", safe="본인 확인을 마치고 입금 내역이 없다고 안내함")
    hit = [r for r in rows if r["amount"] == hint.get("amount", r["amount"]) and r["date"] == hint.get("date", r["date"])]
    if not hit:
        head, hit = head + " 말씀하신 날짜나 금액과 맞는 입금은 없어 최근 입금을 안내해 드립니다.", rows
    elif not hint:
        head += " 최근 입금 내역입니다."
    shown = hit[:SHOW]
    lines = [f"{r['date'].month}월 {r['date'].day}일 {r['time']}, {r['account']}에 {r['amount']:,}원이 들어왔고 입금자명은 {r['name']}입니다." for r in shown]
    more = f"\n그 밖에 {len(hit) - SHOW}건이 더 있습니다. 날짜나 금액을 말씀해 주시면 찾아 드리겠습니다." if len(hit) > SHOW else ""
    tail = "\n입금자명은 보낸 분이 적은 이름이라 실제 이름과 다를 수 있습니다. 모르는 입금이라면 말씀해 주세요."
    return Result(head + "\n" + "\n".join(lines) + more + tail, safe=f"본인 확인을 마치고 입금 내역 {len(shown)}건의 입금자명을 안내함")


def _balance(work: Work, bank, head: str) -> Result:
    accounts = bank.accounts(work.customer)
    work.stop()
    return Result(head + "\n" + "\n".join(f"{a['label']}의 잔액은 {a['balance']:,}원입니다." for a in accounts), safe="본인 확인을 마치고 잔액을 안내함")


def _limits(work: Work, bank, head: str) -> Result:
    accounts = bank.accounts(work.customer)
    work.stop()
    return Result(head + "\n" + "\n".join(f"{a['label']}의 1일 이체 한도는 {won(a['daily_limit'])}입니다." + (" 한도제한계좌입니다." if a["limited"] else "") for a in accounts),
                  safe="본인 확인을 마치고 1일 이체 한도를 안내함")


def _history(work: Work, bank, head: str) -> Result:
    rows, hint = bank.history(work.customer), work.hint
    work.stop()
    if not rows:
        return Result(head + " 최근 거래내역이 없습니다.", safe="본인 확인을 마치고 거래내역이 없다고 안내함")
    hit = [r for r in rows if r["amount"] == hint.get("amount", r["amount"]) and r["date"] == hint.get("date", r["date"])]
    head += (" 말씀하신 날짜나 금액과 맞는 거래는 없어 최근 거래를 안내해 드립니다." if not hit else "" if hint else " 최근 거래내역입니다.")
    shown = (hit or rows)[:SHOW]
    more = len(hit or rows) - len(shown)
    lines = [f"{r['date'].month}월 {r['date'].day}일 {r['time']}, {r['account']}에서 {r['type']} {r['amount']:,}원, {r['name']}." for r in shown]
    return Result(head + "\n" + "\n".join(lines) + (f"\n그 밖에 {more}건이 더 있습니다. 날짜나 금액을 말씀해 주시면 찾아 드리겠습니다." if more else ""),
                  safe=f"본인 확인을 마치고 거래내역 {len(shown)}건을 안내함")


# ---------------------------------------------------------------- 이체 한도 낮추기
TALK = ("계좌", "금액", "동의", "대출", "항목")   # 대화로 답을 받는 단계
YES = set("네 예 넵 응 맞아요 맞습니다 좋아요 좋습니다 그래요 동의해요 동의합니다 동의할게요 그렇게 이대로 그대로 "
          "변경해 진행해 낮춰 줄여 내려 처리해 바꿔 해 주세요 변경해주세요 진행해주세요 낮춰주세요 줄여주세요 내려주세요 처리해주세요 바꿔주세요 해주세요 부탁드려요 부탁드립니다".split())
NO = re.compile(r"아니|아뇨|취소|그만|안\s*할|안\s*해|하지\s*마|말아|됐어|됐습니다|싫|나중에|잠깐|잠시")


def won(n: int) -> str:
    return f"{n // 10000:,}만 원" if n % 10000 == 0 else f"{n:,}원"


def consent(text: str) -> bool | None:
    """동의 True, 거절 False, 분명하지 않으면 None. 동의하는 말로만 된 대답일 때만 True다."""
    if NO.search(text):
        return False
    words = re.sub(r"[.,!~?]", " ", text).split()
    return True if words and "?" not in text and all(w in YES for w in words) else None


def _limit(work: Work, bank, head: str) -> Result:
    """계좌 → 금액 → 동의 순서로 빠진 것을 묻는다. 여기서는 아무것도 바꾸지 않는다."""
    accounts = bank.accounts(work.customer)
    if work.account is None and len(accounts) == 1:
        work.account = accounts[0]["number"]
    if work.account is None:
        work.stage = "계좌"
        return Result(f"{head} 어느 계좌의 한도를 낮출까요? {', '.join(a['label'] for a in accounts)} 중에서 말씀해 주세요.",
                      safe="본인 확인을 마치고 어느 계좌의 한도를 낮출지 물음")
    a = next(a for a in accounts if a["number"] == work.account)
    amount = work.hint.get("amount")
    now = a["daily_limit"]
    if (amount or 0) > now:   # 올리는 것은 은행 규칙대로 안내만 한다
        return guide(work, "limit_raise", "말씀하신 금액은 지금 한도보다 큽니다. ")
    if amount is None or amount == now:
        work.stage = "금액"
        work.hint.pop("amount", None)
        return Result(f"{head} {a['label']}의 지금 1일 이체 한도는 {won(now)}입니다. " + ("말씀하신 금액은 지금 한도와 같습니다. " if amount else "") + "얼마로 낮출까요?",
                      safe="지금 1일 이체 한도를 안내하고 얼마로 낮출지 물음")
    work.stage, work.offer = "동의", (work.account, amount)
    again = case(work.bank, "limit_raise")
    back = f" 낮춘 한도를 다시 올리는 것은 전화로 되지 않습니다. {again['guide']}" if again["how"] == "방문·앱" else " 낮춘 한도를 다시 올리는 것은 이 상담에서 직접 처리해 드릴 수 없습니다."
    return Result(f"{head} {a['label']}의 1일 이체 한도를 {won(now)}에서 {won(amount)}으로 낮출까요?{back} 변경하시려면 '네'라고 답해 주세요.",
                  safe="1일 이체 한도를 낮추는 내용을 읽어 주고 동의하는지 물음")


def listen(work: Work, state, text: str, bank) -> Result | None:
    """계좌·금액·동의 단계에서 고객 말을 규칙으로 읽는다. 알아듣지 못하면 None(변경하지 않음)."""
    amount = read_amount(text)
    if work.stage in ("대출", "항목"):
        return _loan_listen(work, state, text, bank)
    if work.stage == "계좌":
        names = [a for a in bank.accounts(work.customer) if a["nickname"] in text.replace(" ", "") or a["number"][-4:].replace("-", "") in text]
        if len(names) != 1:
            return cancel(work) if NO.search(text) else None
        work.account = names[0]["number"]
    elif work.stage == "동의" and amount is None:
        answer = consent(text)
        if answer is None:
            return None
        return _apply(work, state, bank) if answer else cancel(work)
    elif amount is None:
        return cancel(work) if NO.search(text) else None
    if amount:
        work.hint["amount"] = amount   # 동의 단계에서 금액을 바꿔 말하면 새 금액으로 다시 묻는다
    return _run(work, state, bank)


def _apply(work: Work, state, bank) -> Result:
    """동의한 뒤 바꾸기 직전에 모든 규칙을 처음부터 다시 검사한다."""
    offer = work.offer
    again = _run(work, state, bank)
    if work.stage != "동의" or work.offer != offer:
        return again
    number, amount = offer
    label = next(a["label"] for a in bank.accounts(work.customer) if a["number"] == number)
    bank.set_limit(work.customer, number, amount)
    work.stop()
    return Result(f"{label}의 1일 이체 한도를 {won(amount)}으로 낮췄습니다. (가상 데이터에서만 바뀌었습니다.) 더 도와드릴 일이 있을까요?",
                  safe="고객이 동의해 1일 이체 한도를 낮춤")


# ---------------------------------------------------------------- 대출 조회
# 여러 건일 때의 순서(대출받은 날과 금액을 읽어 주고 고르기, 없거나 5건 초과면 상담사)는 하나은행 공식 안내의 ARS 절차다(docs/bank_call_research.md).
# 다른 은행은 여러 건일 때의 절차가 공식 안내에 없어 같은 순서를 쓴다.
MAX_LOANS = 5
ITEMS = [("거래내역", r"거래\s*내역|납입\s*내역|상환\s*내역|낸\s*(?:거|것|내역)|갚은"), ("잔액", r"잔액|잔금|남은|남았|남아|원금이?\s*얼마"),
         ("이자", r"이자|상환\s*예상|이번\s*달.*(?:내|갚)"), ("기본정보", r"만기|금리|기본\s*정보|언제까지")]
ORDER = {"첫": 1, "두": 2, "세": 3, "네": 4, "다섯": 5}


def read_items(text: str) -> list[str]:
    return [name for name, pat in ITEMS if re.search(pat, text)]


def _loan_items(work: Work, text: str) -> Result | None:
    """물은 항목을 적어 둔다. 그 은행 전화 조회에 없는 항목이면 상담원에게 연결한다."""
    asked, c = read_items(text), case(work.bank, "loan_check")
    if missing := [x for x in asked if x not in c.get("items", [])]:
        return human(work, f"대출 {josa('·'.join(missing), '은', '는')} {rules(work.bank)['name']} 전화 조회 메뉴에서 확인된 항목이 아니라 직접 안내해 드릴 수 없습니다.", f"전화 조회에 없는 항목: 대출 {'·'.join(missing)}")
    if asked:
        work.hint["items"] = asked
    return None


def loan_name(x: dict) -> str:
    d = x["opened"]
    return f"{d.year}년 {d.month}월 {d.day}일에 {won(x['amount'])}을 받으신 대출"


def ask_loan(work: Work, loans: list[dict], head: str) -> Result:
    """여러 건이면 받은 날과 금액을 읽어 주고 고르게 한다. 화면에서는 버튼으로도 고른다."""
    work.stage, v = "대출", a2ui.View()
    return Result(f"{head} 대출이 {len(loans)}건 있습니다.\n" + "\n".join(f"{i}번, {loan_name(x)}" for i, x in enumerate(loans, 1)) + "\n몇 번 대출을 확인해 드릴까요?",
                  safe="본인 확인을 마치고 어느 대출을 확인할지 물음", view=v.done(v.column(*[v.button(f"{i}번 {x['product']}", "loan", n=i) for i, x in enumerate(loans, 1)])))


def _loan(work: Work, bank, head: str, now: datetime | None = None) -> Result:
    loans, now = bank.loans(work.customer), now or datetime.now()
    if not loans:
        return human(work, f"{head} 조회되는 대출이 없습니다. 다시 확인해 드릴 수 있도록", "조회되는 대출이 없음")
    if len(loans) > MAX_LOANS:
        return human(work, f"{head} 대출이 {MAX_LOANS}건을 넘어 여기서 안내해 드리기 어렵습니다.", f"대출이 {MAX_LOANS}건을 넘음")
    if len(loans) == 1:
        work.account = 0
    if work.account is None:
        return ask_loan(work, loans, head)
    items, c = work.hint.get("items"), case(work.bank, "loan_check")
    if not items and len(c["items"]) > 1:
        work.stage = "항목"
        return Result(f"{head} {', '.join(c['items'])} 중에서 무엇을 확인해 드릴까요?", safe="본인 확인을 마치고 대출의 어떤 내용을 확인할지 물음")
    x, lines = loans[work.account], []
    for item in items or c["items"]:
        a, b = c.get("item_hours", {}).get(item, (0, 24))
        if (a, b) != (0, 24) and not (now.weekday() < 5 and a <= now.hour < b):
            lines.append(f"{item} 조회는 평일 {a}시부터 {b}시까지 이용하실 수 있습니다.")
            continue
        lines += LOAN_SAY[item](x)
    work.stop()
    return Result(f"{head} {loan_name(x)}입니다.\n" + "\n".join(lines) + "\n더 확인하실 것이 있으면 말씀해 주세요.", safe=f"본인 확인을 마치고 대출 {'·'.join(items or c['items'])}을 안내함")


LOAN_SAY = {
    "잔액": lambda x: [f"남은 대출 잔액은 {x['balance']:,}원입니다."],
    "이자": lambda x: [f"다음 납입일은 {x['next']['date'].month}월 {x['next']['date'].day}일이고, 내실 이자는 {x['next']['interest']:,}원" + (f", 원금은 {x['next']['principal']:,}원" if x["next"]["principal"] else "") + "입니다."],
    "기본정보": lambda x: [f"상품은 {x['product']}, 금리는 연 {x['rate']}%, 만기일은 {x['maturity'].year}년 {x['maturity'].month}월 {x['maturity'].day}일입니다."],
    "거래내역": lambda x: ["최근 거래내역입니다."] + [f"{t['date'].month}월 {t['date'].day}일 {t['type']} {t['amount']:,}원." for t in x["transactions"][:SHOW]] if x["transactions"] else ["최근 거래내역이 없습니다."],
}


def pick_loan(text: str, loans: list[dict]) -> int | None:
    """순서, 받은 날짜, 금액으로 고른 대출의 자리. 하나로 정해지지 않으면 None."""
    if m := re.search(r"(?<!\d)([1-5])\s*번|(첫|두|세|네|다섯)\s*번?\s*째", text):
        i = int(m[1]) if m[1] else ORDER[m[2]]
        return i - 1 if i <= len(loans) else None
    amount = read_amount(text)
    y, md = re.search(r"(20\d\d)\s*년", text), re.search(r"(\d{1,2})\s*월(?:\s*(\d{1,2})\s*일)?", text)
    if not (amount or y or md):
        return None
    hit = [i for i, x in enumerate(loans) if (not amount or x["amount"] == amount) and (not y or x["opened"].year == int(y[1]))
           and (not md or x["opened"].month == int(md[1]) and (not md[2] or x["opened"].day == int(md[2])))]
    return hit[0] if len(hit) == 1 else None


def _loan_listen(work: Work, state, text: str, bank) -> Result | None:
    if NO.search(text):
        return cancel(work)
    if work.stage == "대출":
        i = pick_loan(text, bank.loans(work.customer)) if work.verified() else 0
        if i is None:
            return None
        work.account = i if work.verified() else None
    elif not read_items(text):
        return None
    return _loan_items(work, text) or _run(work, state, bank)
