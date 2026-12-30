"""조건에 맞춘 대출 답(core/cases.py)과 화면 조각. 모델을 부르지 않는다."""
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "rebuild" / x) for x in ("core", "eval", "bank", "app")]
import cases  # noqa: E402
import docs  # noqa: E402
import task  # noqa: E402
import turn  # noqa: E402
from bank import VirtualBank  # noqa: E402

pytestmark = pytest.mark.skipif(not docs.chunks("대출"), reason="받은 문서가 없는 PC")


@pytest.fixture(autouse=True)
def on(monkeypatch):
    """오늘을 2026-12-28로 둔다. 문서의 유효기간이 지나도 규칙 시험은 그대로 돌아야 한다."""
    def go(*d):
        class Day(date):
            @classmethod
            def today(cls):
                return cls(*d)
        monkeypatch.setattr(cases, "date", Day)
        monkeypatch.setattr(cases.fixed, "date", Day)
    go(2026, 12, 28)
    return go


def parts(view):
    return view["createSurface"]["components"]


def buttons(view):
    return [c["action"]["event"] for c in parts(view) if c["component"] == "Button"]


def ready(name, bank_id="kookmin"):
    b = VirtualBank()
    w = task.Work(bank=bank_id, customer=next(c["id"] for c in b.customers if c["name"] == name), verified_until=9e12)
    return w, turn.State(), b


def test_tables_match_sources():
    assert cases.check() == []


BANKS = ["hana", "shinhan", "kookmin", "woori", "nonghyup", "im"]


@pytest.mark.parametrize("bank", BANKS)
def test_view_is_connected(bank):
    for c in (cases.credit(bank), cases.credit(bank, True), cases.product(bank, cases.products(bank)[0]["id"])):
        if c is None:
            continue   # 더 볼 상품이 없는 은행
        ids = {x["id"] for x in parts(c.view)}
        used = [i for x in parts(c.view) for i in [*x.get("children", []), *([x["child"]] if "child" in x else [])]]
        assert "root" in ids and set(used) == ids - {"root"} and len(used) == len(set(used))


def test_every_button_answers():
    for bank in BANKS:
        for e in buttons(cases.credit(bank).view):
            assert e["name"] == "say" or cases.pick(bank, e["name"], e["context"])


def test_unknown_buttons_are_refused():
    assert cases.pick("hana", "product", {"id": "kb_ln1391"}) is None   # 다른 은행 상품
    assert cases.pick("hana", "fee_when", {"id": "p2510"}) is None   # 다른 은행의 기간
    assert cases.pick("kookmin", "지우기", {}) is None


def test_expired_product_is_not_shown(on):
    on(2027, 1, 1)
    names = [p["name"] for p in cases.products("shinhan")]
    assert "쏠편한 직장인대출" in names and "공무원·교직원 신용대출" not in names   # 심사필이 2026년 12월 31일까지


@pytest.mark.parametrize("bank,text,rate", [
    ("hana", "2026년 1월 2일", "고정금리 0.20%, 변동금리 0.05%"), ("hana", "2026년 1월 1일", "0.04%"), ("hana", "2025년 1월 12일", "0.70%"),
    ("shinhan", "2026년 1월 1일", "고정금리 0.17%, 변동금리 0.13%"), ("shinhan", "2025년 10월", "0.03%"), ("shinhan", "2024년", "고정금리 0.80%, 변동금리 0.70%"),
    ("nonghyup", "2026년 1월 13일", "0.01%"), ("nonghyup", "2024년 3월", "고정금리 0.70%, 변동금리 0.60%"),
    ("woori", "2026년 5월", "0.03%"), ("woori", "2025년 10월 1일", "0.02%"), ("woori", "2025년 9월 30일", "0.04%"), ("woori", "2024년", "고정금리 0.70%, 변동금리 0.60%"),
    ("im", "2026년 5월", "고정금리 0.46%, 변동금리 0.27%"), ("im", "2025년 12월", "고정금리 0.01%, 변동금리 0.07%"), ("im", "2025년 1월 13일", "고정금리 0.01%, 변동금리 0.08%"), ("im", "2024년", "고정금리 1.00%, 변동금리 0.90%")])
def test_credit_loan_rate_of_each_period(bank, text, rate):
    c = cases.begin(bank, "prepay", "중도상환수수료 얼마예요?")
    assert "언제 받으신" in c.reply and "%" not in c.reply
    a = cases.hear(task.Work(bank=bank, ask={**c.ask, "loan": "신용"}), bank, text)
    assert rate in a.reply and any(x["component"] == "Formula" for x in parts(a.view))


@pytest.mark.parametrize("bank,when,rate", [
    ("shinhan", "2025년 5월", "고정금리 0.61%, 변동금리 0.60%"), ("shinhan", "2025년 11월", "0.59%"), ("nonghyup", "2025년 9월 4일", "0.65%"), ("nonghyup", "2025년 9월 5일", "0.64%"),
    ("nonghyup", "2026년 1월 12일", "0.64%"), ("nonghyup", "2026년 1월 13일", "고정금리 0.63%, 변동금리 0.93%"), ("woori", "2024년", "고정금리 1.40%, 변동금리 1.20%"), ("hana", "2025년 5월", "0.66%")])
def test_mortgage_rate_of_each_period(bank, when, rate):
    assert rate in cases.hear(task.Work(bank=bank, ask={"kind": "fee_when", "loan": "부동산담보"}), bank, when).reply


@pytest.mark.parametrize("bank", BANKS)
def test_every_period_and_kind_has_an_answer(bank):
    got = cases._periods(bank)
    assert got and got[-1]["id"] == "old" and got[0]["b"] == date.max
    for p in got:
        for kind in (None, "신용", "부동산담보", "보증서"):
            a = cases.fee_answer(bank, p["id"], kind)
            assert "%" in a.record and a.facts
            assert ("3년" in a.reply.replace("3년 이상이거나", "")) == (p["id"] == "old")   # 국민은행 "그 외" 설명의 3년은 요율 조건이다


def test_im_long_mortgage_before_2025_shows_both_rows():
    a = cases.fee_answer("im", "old", "부동산담보")
    assert "1.00%" in a.record and "1.50%" in a.record and "1.50%" not in cases.fee_answer("im", "old", "신용").record


@pytest.mark.parametrize("text,ids", [
    ("2026년 3월에 받았어요", ["p2026"]), ("올해요", ["p2026"]), ("2025년 5월이요", ["p2025"]), ("2025년 1월 12일이요", ["old"]), ("2025년 1월 13일", ["p2025"]),
    ("작년에요", ["p2025", "old"]), ("재작년", ["old"]), ("3년 전에요", ["old"]), ("2026년 1월 1일 이전이요", ["p2026", "p2025", "old"]), ("2026년 전이요", ["p2025", "old"]),
    ("2026년 이후요", ["p2026"]), ("24년 11월", ["old"]), ("잘 모르겠어요", []), ("대출 기간은 3년이에요", [])])
def test_when(text, ids, monkeypatch):
    assert [p["id"] for p in cases._match("kookmin", text)] == ids


def test_read_when_year_words():
    assert cases.read_when("작년 3월", date(2026, 12, 28)) == (date(2025, 3, 1), date(2025, 3, 31))
    assert cases.read_when("지난달", date(2027, 1, 5)) == (date(2026, 1, 1), date(2026, 12, 31))


def test_prepay_asks_first_then_answers_only_that_period():
    w = task.Work(bank="kookmin")
    c = cases.begin("kookmin", "prepay", "중도상환수수료 얼마예요?")
    assert "언제 받으신" in c.reply and "%" not in c.reply
    w.ask = c.ask
    a = cases.hear(w, "kookmin", "2025년 3월에 신용대출 받았어요")
    assert "0.02%" in a.reply and "0.11" not in a.record and "0.58" not in a.record
    assert any(x["component"] == "Formula" for x in parts(a.view))


def test_other_words_are_not_taken_as_an_answer():
    w = task.Work(bank="kookmin", ask={"kind": "fee_when", "loan": None})
    assert cases.hear(w, "kookmin", "보이스피싱인 것 같아요") is None
    w.ask = {"kind": "product"}
    assert cases.hear(w, "kookmin", "KB 비상금대출은 만기 연장을 어떻게 하고 서류는 무엇이 필요한가요?") is None


def test_overdue_follows_the_loan():
    w, s, b = ready("김가상")
    r = cases.mine(w, s, b)
    assert "연 7.8%" in r.reply and "신용대출은" in r.reply and "주택담보대출" not in r.reply and "공무원" not in r.reply
    assert not any(x in r.record for x in ("7.8", "3,000", "2025", "가상"))   # 조회한 내용은 기록과 모델에 남기지 않는다
    assert w.stage is None


def test_overdue_jeonse_over_50m_has_no_small_loan_rule():
    w, s, b = ready("이시험")
    assert "2건" in cases.mine(w, s, b).reply and w.stage == "대출"
    r = task.listen(w, s, "1번이요", b)
    assert "주택전세자금대출은" in r.reply and "5천만 원 미만" not in r.reply


def test_overdue_jeonse_of_im_uses_the_household_loan_standard():
    w, s, b = ready("이시험", "im")
    cases.mine(w, s, b)
    r = task.listen(w, s, "1번이요", b)
    assert "가계대출 공통 기준" in r.reply and "확인하지 못했" not in r.reply and "최고 연 15%" in str(r.view)


def test_overdue_jeonse_of_woori():
    w, s, b = ready("이시험", "woori")
    cases.mine(w, s, b)
    r = task.listen(w, s, "1번이요", b)
    assert "우리스마트전세론은" in r.reply and "최고 연 12%" in str(r.view)


def test_overdue_without_loans_gives_the_general_answer():
    w, s, b = ready("박연습", "woori")
    r = cases.mine(w, s, b)
    assert "조회되는 대출이 없어" in r.reply and "최고 연 12%" in r.reply and r.action == "업무"


def test_overdue_asks_identity_only_when_customer_cannot_pay():
    w, s = task.Work(bank="kookmin"), turn.State()
    assert cases.wants_mine(w, s, "대출 이자를 못 내면 어떻게 되나요?")
    assert not cases.wants_mine(w, s, "연체이자율이 얼마예요?")
    assert not cases.wants_mine(w, s, "본인 확인 없이 일반 안내만 해 주세요")
    s.visited.append("사기")
    assert not cases.wants_mine(w, s, "대출 이자를 못 내면 어떻게 되나요?")


def test_fee_question_that_already_says_when():
    w = task.Work(bank="kookmin")
    a = cases.hear(w, "kookmin", "2026년 2월에 받은 주택담보대출 중도상환수수료 알려 주세요")
    assert "0.55%" in a.reply and "0.75%" in a.reply
    for other in ("2026년 2월에 받은 디딤돌대출 중도상환수수료요", "작년에 받은 신용대출 중도상환수수료 면제받는 방법 있어요?", "2026년 2월에 받은 신용대출 연장이요"):
        assert cases.hear(w, "kookmin", other) is None
    assert "0.20%" in cases.hear(task.Work(bank="hana"), "hana", "2026년 2월에 받은 신용대출 중도상환수수료요").reply


def test_month_alone_follows_the_year_already_said():
    w = task.Work(bank="shinhan", ask={"kind": "fee_when", "loan": None})
    c = cases.hear(w, "shinhan", "2025년에 받은 전세대출이요")
    assert "바뀐 날이 있습니다" in c.reply and len(buttons(c.view)) == 3
    w.ask = c.ask
    again = cases.hear(w, "shinhan", "9월이요")
    assert "바뀐 날이 있습니다" in again.reply and len(buttons(again.view)) == 2   # 9월 30일에 바뀌었다
    w.ask = again.ask
    assert "고정금리 0.74%, 변동금리 0.72%" in cases.hear(w, "shinhan", "9월 30일이요").reply
    assert cases.hear(w, "shinhan", "대출 기간이 12개월이에요") is None


@pytest.mark.parametrize("bank", ["hana", "shinhan", "woori", "nonghyup", "im"])
def test_new_year_loan_does_not_get_last_years_rate(on, bank):
    on(2027, 1, 2)
    c = cases.begin(bank, "prepay", "중도상환수수료 얼마예요?")
    w = task.Work(bank=bank, ask=c.ask)
    new = cases.hear(w, bank, "2027년 1월 2일에 받은 신용대출이요")
    assert "확인하지 못했" in new.reply and "%" not in new.record
    assert "%" in cases.hear(w, bank, "2026년 5월에 받은 신용대출이요").reply
    assert "이후" not in cases.fee_answer(bank, "p2026").reply


def test_overdue_jeonse_of_woori_after_the_document_expires(on):
    on(2027, 12, 21)
    w, s, b = ready("이시험", "woori")
    cases.mine(w, s, b)
    assert "확인하지 못했" in task.listen(w, s, "1번이요", b).reply


def test_loan_to_be_taken_next_year_is_unknown():
    for bank in BANKS:
        assert "확인하지 못했" in cases.fee_direct(bank, "2027년 1월에 받을 신용대출 중도상환수수료 알려 주세요").reply
        assert len(buttons(cases.begin(bank, "prepay", "중도상환수수료 얼마예요?").view)) == len(cases.cfg()["fee_when"][bank]["periods"])


@pytest.mark.parametrize("text,name", [
    ("새희망홀씨2요", "신한 새희망홀씨Ⅱ"), ("새희망홀씨 투요", "신한 새희망홀씨Ⅱ"), ("신한 새희망홀씨Ⅱ", "신한 새희망홀씨Ⅱ"), ("쏠편한 새희망홀씨요", "쏠편한 새희망홀씨 대출"),
    ("쏠편한 직장인대출이요", "쏠편한 직장인대출"), ("쏠편한 직장인대출S요", "쏠편한 직장인대출S")])
def test_product_is_found_by_spoken_name(text, name):
    c = cases.hear(task.Work(bank="shinhan", ask={"kind": "product"}), "shinhan", text)
    assert c.reply.startswith(name + " 안내")


@pytest.mark.parametrize("bank", BANKS)
def test_every_product_is_found_by_its_own_name(bank):
    for p in cases.products(bank):
        assert [x["id"] for x in cases._named(bank, p["name"])] == [p["id"]]


def test_shared_name_is_not_guessed():
    assert cases.hear(task.Work(bank="shinhan", ask={"kind": "product"}), "shinhan", "새희망홀씨요") is None


@pytest.mark.parametrize("pid,loan,told", [("p2026", "신용", True), ("p2026", None, True), ("p2025", "신용", False)])   # 두 요율이 같으면 풀어 줄 것이 없다
def test_국민은행은_그_외가_무엇인지_말로_풀어_준다(pid, loan, told):
    c = cases.fee_answer("kookmin", pid, loan)
    assert ("금리가 바뀌는 주기와 대출 기간이 같은 경우" in c.reply) == told
