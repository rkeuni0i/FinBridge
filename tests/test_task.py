"""업무 처리(rebuild/core/task.py)와 가상 은행. 모델은 부르지 않는다. 값은 모두 가상 자료다."""
import json
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "rebuild" / x) for x in ("core", "bank", "eval", "app")]
import attempts  # noqa: E402
import task  # noqa: E402
import turn  # noqa: E402
from bank import VirtualBank  # noqa: E402

BANK = VirtualBank()
ME = {"account": "000-0000-0001-11", "name": "김가상", "birth": "900101", "pin": "1357"}
TODAY = date(2026, 12, 22)


@pytest.fixture(autouse=True)
def fresh_attempts(monkeypatch, tmp_path_factory):
    """시험이 실제 횟수 기록을 건드리지 않게 한다."""
    monkeypatch.setattr(attempts, "DIR", tmp_path_factory.mktemp("bank"))
    attempts.clear()


def enter(w, st, who, b=BANK):
    task.verify(w, st, b, **{k: who[k] for k in ("account", "name", "birth")})
    return task.verify(w, st, b, pin=who["pin"])


def begin(text="어제 들어온 50만 원 누가 보냈어요", visited=()):
    w, st = task.Work(), turn.State(current="일반", visited=list(visited))
    return w, st, task.start(w, st, "deposit_sender", text, BANK)


def finish(w, st, who=ME):
    return enter(w, st, who)


@pytest.mark.parametrize("text,want", [
    ("어제 들어온 50만 원 누가 보냈어요", {"date": TODAY - timedelta(1), "amount": 500000}),
    ("오십만원 들어왔는데", {"amount": 500000}),
    ("백이십만 원이요", {"amount": 1200000}),
    ("3만 5천 원 입금된 거", {"amount": 35000}),
    ("120,000원", {"amount": 120000}),
    ("오천 원", {"amount": 5000}),
    ("어제 만오천 원이 나갔는데", {"date": TODAY - timedelta(1), "amount": 15000}),
    ("돈이 만오천 원 나갔어요", {"amount": 15000}),
    ("만 원이요", {"amount": 10000}),
    ("만이천 원 나간 거요", {"amount": 12000}),
    ("이만 원이요", {"amount": 20000}),
    ("5 만 원", {"amount": 50000}),
    ("백 만 원", {"amount": 1000000}),
    ("12월 20일에 들어온 돈", {"date": date(2026, 12, 20)}),
    ("12월 30일", {"date": date(2025, 12, 30)}),
    ("그저께 입금", {"date": TODAY - timedelta(2)}),
    ("3일 전에", {"date": TODAY - timedelta(3)}),
    ("엊그제쯤 들어왔어요", {}),
    ("2월 30일", {}),
    ("누가 보냈는지 궁금해요", {}),
])
def test_read_hint(text, want):
    assert task.read_hint(text, TODAY) == want


def test_lookup_needs_both_steps_then_answers_only_what_was_asked():
    w, st, r = begin()
    assert w.stage == "정보" and "박예시" not in r.reply
    r = finish(w, st)
    assert "500,000원" in r.reply and "박예시" in r.reply and "최견본" not in r.reply
    assert w.stage is None and w.verified()


def test_result_kept_for_model_has_no_personal_data():
    w, st, _ = begin()
    r = finish(w, st)
    assert not any(x in r.record for x in ("박예시", "500,000", "0001", "입출금통장"))


def test_verified_customer_is_not_asked_again_until_it_expires():
    w, st, _ = begin()
    finish(w, st)
    assert "최견본" in task.start(w, st, "deposit_sender", "12만 원은 누가 보냈어요", BANK).reply
    w.verified_until = 0
    assert task.start(w, st, "deposit_sender", "12만 원은요", BANK).reply and w.stage == "정보"


def test_wrong_answers_look_the_same_and_pin_is_always_asked():
    seen = set()
    for wrong in ({"pin": "0000"}, {"name": "김가짜"}, {"birth": "900102"}, {"account": "999-9999-9999-99"}):
        w, st, _ = begin()
        first = task.verify(w, st, BANK, **{k: {**ME, **wrong}[k] for k in ("account", "name", "birth")})
        seen.add((first.reply, task.verify(w, st, BANK, pin={**ME, **wrong}["pin"]).reply))
        assert not w.verified()
        attempts.clear()
    assert len(seen) == 1


def test_three_failures_lock_the_customer_in_every_call():
    w, st, _ = begin()
    for _ in range(3):
        assert w.stage == "정보"
        r = enter(w, st, {**ME, "pin": "0000"})
    assert r.action == "상담원" and w.stage is None
    with pytest.raises(ValueError):
        task.verify(w, st, BANK, **ME)
    w, st, _ = begin()   # 새 상담에서 맞게 넣어도 막힌다
    assert enter(w, st, ME).action == "상담원" and not w.verified()
    w, st, _ = begin()   # 다른 고객은 그대로 된다
    assert enter(w, st, FULL).action == "업무"


def test_failures_add_up_across_calls_and_accounts_and_success_clears():
    for n in ("000-0000-0002-22", "000-0000-0002-33"):   # 같은 고객의 두 계좌는 합쳐서 센다
        w, st, _ = begin()
        enter(w, st, {**TWO, "account": n, "pin": "0000"})
    w, st, _ = begin()
    assert enter(w, st, TWO).action == "업무" and w.verified()
    w, st, _ = begin()
    enter(w, st, {**TWO, "pin": "0000"})
    assert w.stage == "정보"   # 성공한 뒤에는 처음부터 다시 센다


def test_unknown_account_locks_too_and_lock_expires(monkeypatch):
    ghost = {**ME, "account": "999-9999-9999-99"}
    for _ in range(3):
        w, st, _ = begin()
        last = enter(w, st, ghost)
    assert last.action == "상담원"
    now = attempts.time.time()
    monkeypatch.setattr(attempts.time, "time", lambda: now + attempts.LOCK_SECONDS + 1)
    w, st, _ = begin()
    assert enter(w, st, ghost).action == "업무" and w.stage == "정보"


def test_parallel_guesses_cannot_pass_the_limit():
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as ex:
        assert sum(ex.map(lambda _: attempts.take("고객:x"), range(24))) == attempts.MAX_FAILS


def test_attempt_file_has_no_numbers():
    w, st, _ = begin()
    enter(w, st, {**ME, "pin": "0000"})
    with attempts.db.conn() as c:
        raw = str(c.execute("select * from attempts").fetchall())
    assert raw != "[]"
    assert not any(x in raw for x in ("00000000111", "김가상", "900101", "고객:c1"))


@pytest.mark.parametrize("bad", [{"account": ""}, {"name": " "}, {"birth": "90"}])
def test_incomplete_form_is_not_a_failure(bad):
    w, st, _ = begin()
    task.verify(w, st, BANK, **{k: {**ME, **bad}[k] for k in ("account", "name", "birth")})
    assert w.stage == "정보" and w.fails == 0
    task.verify(w, st, BANK, **{k: ME[k] for k in ("account", "name", "birth")})
    task.verify(w, st, BANK, pin="12")
    assert w.stage == "비밀번호" and w.fails == 0


@pytest.mark.parametrize("text,want", [("1357이요", "[번호]이요"), ("1 3 5 7", "[번호]"), ("900101-1", "[번호]"), ("50만 원이요", "50만 원이요"), ("120000원", "120000원"), ("12월 20일", "12월 20일")])
def test_numbers_typed_in_chat_are_hidden_while_verifying(text, want):
    w, _, _ = begin()
    assert task.hide(w, text) == want
    w.stop()
    assert task.hide(w, text) == text


def test_fraud_suspicion_blocks_but_advice_visit_does_not():
    assert begin(visited=["사기", "일반"])[2].action == "상담원"
    assert begin(visited=["일반", "사기(잠깐)"])[2].action == "업무"
    w, st, _ = begin()
    task.verify(w, st, BANK, **{k: ME[k] for k in ("account", "name", "birth")})
    st.visited.append("사기")   # 확인하는 사이에 의심이 드러난 경우
    r = task.verify(w, st, BANK, pin=ME["pin"])
    assert r.action == "상담원" and "박예시" not in r.reply


def test_other_customers_and_edge_cases():
    w, st, _ = begin("10만 원 누가 보냈어요")
    r = finish(w, st, TWO)
    assert "정모형" in r.reply and "한표본" in r.reply and "박예시" not in r.reply
    w, st, _ = begin()
    assert "없습니다" in finish(w, st, FULL).reply
    w, st, _ = begin("77만 원 누가 보냈어요")
    assert "맞는 입금은 없어" in finish(w, st).reply


@pytest.mark.parametrize("text,want", [
    ("300만 원으로 올려 주세요", 3000000), ("1일 300만 원이요", 3000000), ("하루 삼백만 원", 3000000), ("2백만 원", 2000000),
    ("5백만원까지", 5000000), ("삼백 오십만 원", 3500000), ("300만으로요", 3000000), ("5천만 원", 50000000), ("천만 원", 10000000),
    ("1억 원", 100000000), ("1억 5천만 원", 150000000), ("3,000,000원", 3000000), ("이 50만 원", 500000),
    ("100만 원에서 300만 원으로", None), ("이만 끊을게요", None), ("한도 좀 올려 주세요", None), ("300이요", None), ("두 배로", None), ("일이삼만 원", None),
])
def test_read_amount(text, want):
    assert task.read_amount(text) == want


@pytest.mark.parametrize("text,want", [
    ("네", True), ("네, 변경해 주세요", True), ("예 맞습니다.", True), ("동의합니다", True), ("네 낮춰 주세요", True), ("네 올려 주세요", None),
    ("아니요", False), ("네 아니 잠깐만요", False), ("안 할래요", False), ("네, 하지 마세요", False), ("그만할게요", False),
    ("네?", None), ("네 근데 수수료 있어요", None), ("글쎄요", None), ("", None), ("제 아들이 올리래요", None), ("네 엄마", None),
])
def test_consent_is_only_a_clear_yes(text, want):
    assert task.consent(text) is want


TWO = {"account": "000-0000-0002-22", "name": "이시험", "birth": "851231", "pin": "2468"}
FULL = {"account": "000-0000-0003-44", "name": "박연습", "birth": "000229", "pin": "3690"}


def limit(text, who=ME, bank_id="hana"):
    """본인 확인까지 마친 한도 낮추기. 은행은 시험마다 새로 만든다."""
    b, w, st = VirtualBank(), task.Work(bank=bank_id), turn.State(current="일반", visited=["일반"])
    r = task.start(w, st, "limit_lower", text, b)
    if w.stage == "정보":
        r = enter(w, st, who, b)
    return b, w, st, r


def limits(b):
    return [a["daily_limit"] for c in b.customers for a in c["accounts"]]


BEFORE = limits(VirtualBank())


def test_limit_changes_only_after_yes():
    b, w, st, r = limit("이체 한도 300만 원으로 낮춰 주세요")
    assert w.stage == "동의" and "500만 원에서 300만 원" in r.reply and "영업점" in r.reply and limits(b) == BEFORE
    assert task.listen(w, st, "네 근데 수수료 있어요", b) is None and limits(b) == BEFORE
    r = task.listen(w, st, "네, 변경해 주세요", b)
    assert limits(b) == [3000000, *BEFORE[1:]] and w.stage is None
    assert "입출금통장" not in r.record


@pytest.mark.parametrize("answer", ["아니요", "그만할게요", "네 아니 잠깐만요"])
def test_no_means_no(answer):
    b, w, st, _ = limit("이체 한도 300만 원으로 낮춰 주세요")
    task.listen(w, st, answer, b)
    assert limits(b) == BEFORE and w.stage is None


def test_new_amount_needs_new_yes():
    b, w, st, _ = limit("이체 한도 300만 원으로 낮춰 주세요")
    r = task.listen(w, st, "네 아니 200만 원으로요", b)
    assert "200만 원" in r.reply and limits(b) == BEFORE
    task.listen(w, st, "네", b)
    assert limits(b)[0] == 2000000


def test_raising_is_only_guided_at_every_step():
    r = limit("600만 원으로 바꿔 주세요")[3]
    assert r.action == "안내" and "영업점" in r.reply and "500만" not in r.reply
    b, w, st, _ = limit("한도 좀 바꿔 주세요")
    assert w.stage == "금액"
    assert task.listen(w, st, "천만 원이요", b).action == "안내" and w.stage is None and limits(b) == BEFORE
    b, w, st, _ = limit("300만 원으로 낮춰 주세요")
    assert task.listen(w, st, "아니 700만 원으로 해 주세요", b).action == "안내" and limits(b) == BEFORE
    w, st = task.Work(bank="hana"), turn.State(current="일반")
    assert task.start(w, st, "limit_raise", "한도 올려 주세요", b).action == "안내" and w.stage is None   # 본인 확인도 묻지 않는다
    for bad in (6000000, 5000000, 0):
        with pytest.raises(ValueError):
            b.set_limit("c1", "000-0000-0001-11", bad)


def test_same_amount_is_asked_again():
    b, w, st, r = limit("500만 원으로 바꿔 주세요")
    assert w.stage == "금액" and "같습니다" in r.reply


def test_two_accounts():
    b, w, st, r = limit("50만 원으로 낮춰 주세요", TWO)
    assert w.stage == "계좌" and "생활비통장" in r.reply and "생활비통장" not in r.record
    assert task.listen(w, st, "그거요", b) is None
    assert "300만 원에서 50만 원" in task.listen(w, st, "모임 통장이요", b).reply


def test_rules_are_checked_again_right_before_change():
    b, w, st, _ = limit("300만 원으로 낮춰 주세요")
    st.visited.append("사기")
    assert task.listen(w, st, "네", b).action == "상담원" and limits(b) == BEFORE
    b, w, st, _ = limit("300만 원으로 낮춰 주세요")
    w.verified_until = 0
    task.listen(w, st, "네", b)
    assert w.stage == "정보" and limits(b) == BEFORE
    b, w, st, _ = limit("300만 원으로 낮춰 주세요")
    b.customers[0]["accounts"][0]["daily_limit"] = 2000000   # 그 사이에 다른 곳에서 더 낮춘 경우
    assert task.listen(w, st, "네", b).action == "안내" and limits(b)[0] == 2000000


@pytest.mark.parametrize("name,want", [("balance", "3,284,500원"), ("limit_check", "500만 원"), ("history", "가상마트")])
def test_other_lookups(name, want):
    w, st = task.Work(bank="woori"), turn.State(current="일반")
    task.start(w, st, name, "어제 4만 2천 원 나간 거요" if name == "history" else "알려 주세요", BANK)
    r = enter(w, st, ME)
    assert want in r.reply and want not in r.record and w.stage is None


# ---------------------------------------------------------------- 은행별 규칙표
BANKS = task.banks()["banks"]


def test_bank_table_is_complete():
    names = set(task.cfg()["tasks"])
    assert names == set(task.cfg()["options"]) - {"none"}
    for b in BANKS.values():
        listed = [t for c in b["cases"] for t in c.get("tasks", ())]
        assert sorted(listed) == sorted(names), b["name"]   # 모든 업무가 한 번씩만 있다
        for c in b["cases"]:
            assert c["how"] in ("전화", "방문·앱", "확인 못 함") and c["cats"] and set(c["cats"]) <= {"일반", "카드", "대출", "사기"}
            assert c["how"] == "확인 못 함" or c["src"] in b["sources"], c["case"]   # 확인했다고 적은 것에는 출처가 있다
            assert c["how"] != "방문·앱" or c["guide"]
            assert c["how"] != "확인 못 함" or c["ask"] and c["look"], c["case"]   # 못 찾은 것에는 물어볼 질문과 찾아본 결과가 있다


@pytest.mark.parametrize("bank_id", list(BANKS))
def test_app_button_only_with_official_source(bank_id):
    b, w = BANKS[bank_id], task.Work(bank=bank_id)
    r = task.start(w, turn.State(current="일반"), "limit_raise", "한도 올려 주세요", BANK)
    assert bool(r.view) == (bank_id in ("hana", "kookmin", "woori"))
    if r.view:
        assert b["app"]["ios"].isdigit() and "앱" in r.reply and b["sources"][task.case(bank_id, "limit_raise")["src"]]["url"]
    risky = task.start(task.Work(bank=bank_id), turn.State(current="일반", visited=["사기"]), "limit_raise", "한도 올려 주세요", BANK)
    assert risky.view is None and risky.action == "상담원"


@pytest.mark.parametrize("bank_id", list(BANKS))
def test_every_task_follows_the_bank_rule(bank_id):
    for name, t in task.cfg()["tasks"].items():
        w, st = task.Work(bank=bank_id), turn.State(current=t.get("cat", "일반"))
        r, how = task.start(w, st, name, "해 주세요", BANK), task.case(bank_id, name)["how"]
        assert (w.stage == "정보") == (bool(t.get("ready")) and how == "전화")
        if w.stage is None:
            assert r.action == ("안내" if how == "방문·앱" else "상담원")
            assert ("확인하지 못했습니다" in r.reply) == (how == "확인 못 함" or "확인하지 못했습니다" in task.case(bank_id, name).get("say", ""))


def test_woori_does_not_lower_by_phone():
    _, w, _, r = limit("300만 원으로 낮춰 주세요", bank_id="woori")
    assert r.action == "안내" and "영업점" in r.reply and w.stage is None


def test_document_matches_the_table():
    import make_doc
    assert (ROOT / "docs" / "bank_phone_tasks.md").read_text(encoding="utf-8") == make_doc.build()


# ---------------------------------------------------------------- 대출 조회
ID = {"김가상": ("000-0000-0001-11", "900101", "1357"), "이시험": ("000-0000-0002-22", "851231", "2468"),
      "박연습": ("000-0000-0003-44", "000229", "3690"), "최다건": ("000-0000-0004-55", "780707", "4812")}


def loan(who, text, bank_id="shinhan"):
    b, w, st = VirtualBank(), task.Work(bank=bank_id), turn.State(current="대출")
    r = task.start(w, st, "loan_check", text, b)
    if w.stage == "정보":
        number, birth, pin = ID[who]
        task.verify(w, st, b, account=number, name=who, birth=birth)
        r = task.verify(w, st, b, pin=pin)
    return b, w, st, r


def test_single_loan_is_told_right_after_the_check():
    _, w, _, r = loan("김가상", "대출 잔액 얼마 남았어요")
    assert "30,000,000원" in r.reply and w.stage is None and "30,000,000" not in r.record and "2025" not in r.record


@pytest.mark.parametrize("pick,balance", [("두 번째요", "1,850,000원"), ("2번이요", "1,850,000원"), ("300만 원 받은 거요", "1,850,000원"), ("8월에 받은 거", "80,000,000원"), ("2024년 거요", "80,000,000원")])
def test_customer_picks_one_of_several_loans(pick, balance):
    b, w, st, r = loan("이시험", "대출 잔액 알려 주세요")
    assert w.stage == "대출" and "2024년 8월 20일" in r.reply and "1,850,000" not in r.reply and "8월" not in r.record
    assert balance in task.listen(w, st, pick, b).reply


def test_unclear_pick_is_asked_again():
    b, w, st, _ = loan("이시험", "대출 잔액 알려 주세요")
    assert task.listen(w, st, "그거요", b) is None and "첫 번째" in task.remind(w, "그거요").reply
    assert task.listen(w, st, "5번이요", b) is None and w.stage == "대출"


@pytest.mark.parametrize("who", ["박연습", "최다건"])
def test_no_loan_or_too_many_goes_to_a_person(who):
    assert loan(who, "대출 잔액 알려 주세요")[3].action == "상담원"


def test_item_is_asked_when_not_said():
    b, w, st, r = loan("김가상", "제 대출 조회해 주세요")
    assert w.stage == "항목" and "이자" in r.reply
    assert "120,000원" in task.listen(w, st, "이자요", b).reply


def test_item_missing_from_the_bank_menu_goes_to_a_person_before_the_check():
    _, w, _, r = loan("김가상", "대출 이자 얼마예요", "kookmin")
    assert r.action == "상담원" and w.stage is None and not w.verified()


def test_item_hours_are_followed():
    from datetime import datetime
    for now, open_ in ((datetime(2026, 12, 21, 10), True), (datetime(2026, 12, 21, 20), False), (datetime(2026, 12, 20, 10), False)):
        w = task.Work(bank="woori", task="loan_check", customer="c1", hint={"items": ["이자"]})
        assert ("120,000원" in task._loan(w, VirtualBank(), "네.", now).reply) == open_


def test_only_the_categorys_tasks_are_offered():
    assert "card_lost" in task.options("카드") and "limit_lower" not in task.options("카드") and "none" in task.options("대출")


# ---------------------------------------------------------------- 화면 서버까지 이어서
def stored(app) -> str:
    """상담하는 동안 DB에 쓴 것 전부(가상 고객 표는 빼고)."""
    with app.docs.db.conn() as c:
        return "".join(str(c.execute(f"select * from {t}").fetchall()) for t in ("talks", "turns", "live", "attempts"))


@pytest.fixture
def app(monkeypatch, tmp_path):
    import agent
    agent.docs.db.wipe()
    sent = []

    fresh = VirtualBank()
    monkeypatch.setattr(agent, "bank", lambda: fresh)

    def fake_send(body, *a, **k):
        if agent.down:
            raise RuntimeError("시험용 실패")
        sent.append(json.dumps(body, ensure_ascii=False))
        text = body["input"].split('"지금 고객 말":')[-1]
        fraud, p = "검사라는" in text, {}
        if "task" in body["questions"]:
            c = next((k for k in ("card_lost",) if k in body["questions"]["task"]["criteria"] and "분실" in text), None) or ("limit_raise" if "올려" in text else "limit_lower" if "한도" in text else "cancel" if "그만" in text else "deposit_sender" if "누가" in text else "none")
            return {"response": {"answers": {"task": {"choice": c, "probabilities": {c: 0.99}}}}, "초": 0}
        pick = {"category": "general", "stated": "said", "relation": "new" if "대출" in text else "continue", "human": "not_asking", "advice": "not_asking",
                "after_visit": "back", "clear": "unclear" if "다 주고" in text else "clear", "fraud": "suspected" if fraud else "none", "urgency": "normal"}
        if "대출" in text:
            pick["category"] = "loan"
        if "카드" in text:
            pick.update(category="card", relation="new")
        return {"response": {"answers": {q: {"choice": pick[q], "confidence": .99, "probabilities": {pick[q]: .99, **p}} for q in body["questions"]}}, "초": 0}
    monkeypatch.setattr(agent.turn.decision_top4, "send", fake_send)
    monkeypatch.setattr(agent, "answer", lambda *a: {"답": "사기 안내", "사실": [], "비용": 0})
    monkeypatch.setattr(agent.doc_answer, "reply", lambda *a: {"답": "문서 안내", "사실": [], "비용": 0})   # 실제 모델을 부르지 않게
    agent.sent, agent.dir, agent.down = sent, tmp_path, False
    return agent


def test_nothing_private_reaches_model_or_log(app):
    sid = "test-0001"
    assert app.chat("어제 들어온 50만 원 누가 보냈어요", sid)["업무"]["입력창"] == "정보"
    assert "창에" in app.chat("000-0000-0001-11이에요", sid)["reply"]
    assert app.verify(sid, ME)["업무"]["입력창"] == "비밀번호"
    app.chat("1357이에요", sid)
    assert "박예시" in app.verify(sid, ME)["reply"]
    app.chat("네 고마워요", sid)
    everything = "".join(app.sent) + stored(app)
    for secret in ("박예시", "500,000", "0000-0001", "900101", "1357", "김가상"):
        assert secret not in everything, secret
    assert "입금자명을 안내함" in everything


@pytest.mark.parametrize("text", ["대출 연장할래요", "검사라는 사람이 전화했어요", "그만할게요"])
def test_leaving_the_task_closes_the_window(app, text):
    sid = "test-0002"
    app.chat("누가 보냈는지 봐 주세요", sid)
    assert app.chat(text, sid)["업무"]["입력창"] is None
    with pytest.raises(ValueError):
        app.verify(sid, ME)


def start_limit(app, sid):
    app.chat("이체 한도 300만 원으로 낮춰 주세요", sid)
    app.verify(sid, ME)
    return app.verify(sid, ME)


def test_limit_through_the_server(app):
    sid = "test-0003"
    assert start_limit(app, sid)["업무"]["입력창"] == "동의"
    out = app.chat("네, 변경해 주세요", sid)
    assert "낮췄습니다" in out["reply"] and limits(app.bank())[0] == 3000000
    app.chat("고마워요", sid)
    everything = "".join(app.sent) + stored(app)
    for secret in ("입출금통장", "500만 원", "0000-0001", "900101"):
        assert secret not in everything, secret


@pytest.mark.parametrize("text", ["검사라는 사람이 시켰어요", "대출 연장할래요"])
def test_yes_after_leaving_does_nothing(app, text):
    sid = f"test-0004-{len(text)}"
    start_limit(app, sid)
    app.chat(text, sid)
    app.chat("네", sid)
    assert limits(app.bank()) == BEFORE


def test_no_change_when_fraud_check_is_down(app, monkeypatch):
    sid = "test-0005"
    start_limit(app, sid)
    app.down = True
    assert app.chat("네", sid)["업무"]["처리"] == "상담원" and limits(app.bank()) == BEFORE


def test_bank_is_fixed_at_the_start_and_card_is_guided(app):
    out = app.chat("이체 한도 300만 원으로 낮춰 주세요", "test-0006", "woori")
    assert out["업무"]["은행"] == "우리은행" and out["업무"]["처리"] == "안내"
    assert app.chat("한도 올려 주세요", "test-0006", "hana")["업무"]["은행"] == "우리은행"
    out = app.chat("카드 분실했어요", "test-0007", "im")
    assert out["업무"]["처리"] == "상담원" and "#1" in out["reply"]


# ---------------------------------------------------------------- 사기 담당의 확인 단계
@pytest.fixture
def check(monkeypatch, tmp_path):
    """판단 모델 자리에 정해진 답을 넣는다. pick: 사기 의심인지, 확인 단계의 답."""
    import agent
    fresh, sent, now = VirtualBank(), [], {"check": "withdrawal", "fraud": True, "cat": "fraud", "relation": "continue", "human": "not_asking", "task": "none", "fail": False}
    agent.docs.db.wipe()
    monkeypatch.setattr(agent, "bank", lambda: fresh)

    def send(body, *a, **k):
        q = body["questions"]
        if now["fail"] and "check" in q:
            raise RuntimeError("시험용 실패")
        sent.append(json.dumps(body, ensure_ascii=False))
        if "check" in q or "task" in q:
            name = "check" if "check" in q else "task"
            return {"response": {"answers": {name: {"choice": now[name], "probabilities": {now[name]: now.get("p", .99)}}}}, "초": 0}
        pick = {"category": now["cat"], "stated": "said", "relation": now["relation"], "human": now["human"], "advice": "not_asking", "after_visit": "back",
                "fraud": "suspected" if now["fraud"] else "none", "urgency": "urgent" if "urgent" in q["urgency"]["criteria"] else list(q["urgency"]["criteria"])[0]}
        return {"response": {"answers": {n: {"choice": pick[n], "confidence": .99, "probabilities": {pick[n]: .99}} for n in q}}, "초": 0}
    monkeypatch.setattr(agent.turn.decision_top4, "send", send)
    monkeypatch.setattr(agent, "answer", lambda *a: {"답": "사기 안내", "사실": [], "비용": 0})
    monkeypatch.setattr(agent.doc_answer, "reply", lambda *a: {"답": "문서 안내", "사실": [], "비용": 0})   # 실제 모델을 부르지 않게

    class Call:
        bank = fresh

        def __init__(self):
            self.sid = f"check-{uuid.uuid4()}"
        def say(self, text, **k):
            now.update({"p": .99, **k})
            return agent.chat(text, self.sid)
        def identify(self, who="김가상"):
            number, birth, pin = ID[who]
            agent.verify(self.sid, {"account": number, "name": who, "birth": birth})
            return agent.verify(self.sid, {"pin": pin})
        def log(self):
            return "".join(sent) + "".join(p.read_text(encoding="utf-8") for p in tmp_path.iterdir())
    return Call


def test_unknown_withdrawal_is_checked_before_it_is_called_fraud(check):
    c = check()
    out = c.say("모르는 돈이 제 통장에서 빠져나갔어요")
    assert out["업무"]["입력창"] == "정보" and out["상태"]["checking"] and "사기" not in out["상태"]["visited"] and out["상태"]["urgency"] == "확인 필요"
    out = c.identify()
    assert "가상마트" in out["reply"] and "박예시" not in out["reply"] and out["업무"]["입력창"] == "확인"   # 출금만 읽어 준다
    out = c.say("아 마트에서 쓴 거네요", check="mine", fraud=False)
    assert out["상태"]["current"] == "일반" and not out["상태"]["checking"] and out["상태"]["urgency"] == "일반"
    out = c.say("한도 300만 원으로 낮춰 주세요", cat="general", relation="new", task="limit_lower")   # 풀렸으니 변경도 된다
    assert out["업무"]["입력창"] == "동의"
    assert not any(x in c.log() for x in ("가상마트", "42,000", "김가상", "1357"))


def test_not_mine_goes_to_a_person_and_stays_fraud(check):
    c = check()
    c.say("모르는 돈이 빠져나갔어요")
    c.identify()
    out = c.say("모르는 거래예요", check="not_mine")
    assert out["업무"]["처리"] == "상담원" and "지급정지" in out["reply"] and out["상태"]["visited"][-1] == "사기" and out["상태"]["urgency"] == "긴급"
    out = c.say("잔액 알려 주세요", fraud=False, cat="general", relation="new", task="balance")
    assert out["업무"]["처리"] == "상담원"   # 확인된 뒤에는 조회도 하지 않는다


@pytest.mark.parametrize("kind", ["danger", "other"])
def test_other_fraud_words_skip_the_check(check, kind):
    out = check().say("검사라는 사람이 시켜서 돈을 보냈어요", check=kind)
    assert out["reply"] == "사기 안내" and out["상태"]["visited"] == ["사기"] and not out["상태"]["checking"]


def test_danger_during_the_check_skips_it(check):
    c = check()
    c.say("모르는 돈이 빠져나갔어요")
    out = c.say("아까 앱을 깔았어요", check="danger")
    assert out["업무"]["입력창"] is None and out["상태"]["visited"][-1] == "사기" and out["reply"] == "사기 안내"


def test_only_lookups_while_checking(check):
    c = check()
    c.say("모르는 돈이 빠져나갔어요")
    c.identify()
    out = c.say("한도 낮춰 주세요", check="unclear", fraud=False, cat="general", relation="new", task="limit_lower")
    assert out["업무"]["처리"] == "상담원" and out["상태"]["checking"]
    assert "3,284,500원" in c.say("잔액 알려 주세요", task="balance")["reply"]


def test_weak_yes_does_not_clear(check):
    c = check()
    c.say("모르는 돈이 빠져나갔어요")
    c.identify()
    assert c.say("그런가", check="mine", p=.7)["상태"]["checking"]
    assert c.say("음", check="unclear")["업무"]["처리"] == "상담원"   # 두 번 분명하지 않으면 넘긴다


def test_failures_go_to_a_person(check):
    c = check()
    c.say("모르는 돈이 빠져나갔어요")
    assert c.say("네", fail=True)["상태"]["visited"][-1] == "사기"
    c = check()
    c.say("모르는 돈이 빠져나갔어요", fail=False, check="withdrawal")
    assert c.say("확인 안 할래요", check="quit")["업무"]["처리"] == "상담원"


def test_unknown_loan(check):
    c = check()
    out = c.say("신청한 적 없는 돈을 빌렸다고 문자가 왔어요", check="loan")
    assert "링크는 누르지" in out["reply"] and out["업무"]["입력창"] == "정보"
    out = c.identify("박연습")   # 대출 없음: 안전하다고 하지 않고 다른 금융회사 확인 방법을 말한다
    assert out["업무"]["처리"] == "상담원" and "credit4u" in out["reply"] and "다른 금융회사" in out["reply"] and out["상태"]["visited"][-1] == "사기"
    c = check()
    c.say("신청한 적 없는 돈을 빌렸다고 문자가 왔어요", check="loan")
    assert "2건" in c.identify("이시험")["reply"]
    assert c.say("아 전세 때 받은 거네요", check="mine", fraud=False)["상태"]["current"] == "대출"
    assert "8천만" not in c.log() and "8,000만" not in c.log()


def test_amount_narrows_the_list_and_returns_to_the_earlier_agent(check):
    c = check()
    c.say("카드 연회비가 얼마예요", cat="card", fraud=False)
    c.say("모르는 돈이 빠져나갔어요", cat="fraud", fraud=True, check="withdrawal")
    c.identify()
    assert "맞는 출금은 없어" in c.say("5만 원이요", check="detail")["reply"]
    assert c.say("제 거네요", check="mine")["상태"]["current"] == "카드"


def test_check_texts_have_facts():
    import fraud_check
    assert fraud_check.check() == []
