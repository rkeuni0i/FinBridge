"""고객의 상황에 맞춘 중도상환수수료 답: 사실은 규칙이 고르고 말은 LLM이 쓴다(doc_answer.fee_reply). 모델은 부르지 않는다."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "rebuild" / x) for x in ("core", "eval", "bank", "app")]
import cases  # noqa: E402
import doc_answer  # noqa: E402
import docs  # noqa: E402
import task  # noqa: E402

pytestmark = pytest.mark.skipif(not docs.chunks("대출"), reason="받은 문서가 없는 PC")
BANKS = ["hana", "shinhan", "kookmin", "woori", "nonghyup", "im"]


def written(says, found=True, stop=None):
    """ask()가 돌려주는 것. says: [(문장, 근거로 댄 사실의 자리)]"""
    def go(agent, bank, text, got, talk="", on_say=None, ask_meaning=True, system="", asked="", **how):
        go.got, go.asked, go.system = got, asked, system
        parts = [{"문장": s, "근거": [got[i] for i in e], "걸린 것": [], "뜻 확인": None} for s, e in says]
        return {"찾음": found, "답": " ".join(s for s, _ in says), "근거": [c for p in parts for c in p["근거"]], "문장": parts, "막힘": stop, "없는 id": [],
                "초": 1.0, "첫 문장": 1.0, "모델": "m", "입력": 1, "출력": 1, "비용": 0.001, "request": None}
    return go


@pytest.mark.parametrize("bank", BANKS)
def test_facts_have_sources(bank):
    for p in [None, *(x["id"] for x in cases._periods(bank) if x["id"] != "unknown")]:
        got = cases.fee_facts(bank, p, "신용")
        assert len(got) == (3 if p else 2) and all(x["from"] and x["text"] for x in got)


def test_only_the_asked_loan_is_given():
    text = cases.fee_facts("hana", "p2025", "보증서")[0]["text"]
    assert "0.61%" in text and "0.04%" not in text and "0.66%" not in text


def test_no_near_maturity_rule_where_source_has_none():
    for bank in ("kookmin", "shinhan"):
        assert "만기까지" not in cases.cfg()["free"][bank][0]["s"]


def test_when_is_carried_over():
    known = {"id": "p2025", "loan": "신용"}
    c = cases.begin("hana", "prepay", "그럼 전세대출은요?", known)
    assert c.fee == {"id": "p2025", "loan": "보증서", "carried": True} and c.ask["kind"] == "fee_when"
    assert cases.begin("hana", "prepay", "신용대출이 아니라 전세대출이었어요", known).fee["loan"] is None   # 둘을 말하면 앞의 것으로 정하지 않는다
    assert cases.begin("hana", "prepay", "2026년 2월에 받은 건요?", known).fee["id"] == "p2026"
    assert cases.begin("hana", "prepay", "신용대출 받은 지 4년 됐어요", known).fee["id"] is None
    assert cases.begin("hana", "prepay", "중도상환수수료요").fee["id"] is None


def test_reply_uses_facts_and_hides_table_when_free(monkeypatch):
    c = cases.fee_answer("hana", "p2025", "신용")
    monkeypatch.setattr(doc_answer, "ask", f := written([("내지 않으셔도 됩니다.", [1])]))
    r = doc_answer.fee_reply("hana", c, "만기가 두 달 남았어요", [{"role": "고객", "text": "작년 3월이요"}])
    assert r["화면"] is None and r["사실"][0]["source"] == "doc:hana_credit_desc" and "작년 3월" in f.asked
    monkeypatch.setattr(doc_answer, "ask", written([("요율은 0.04%입니다.", [0])]))
    assert doc_answer.fee_reply("hana", c, "얼마예요", [])["화면"] == c.view


@pytest.mark.parametrize("bad", [written([], found=False), written([("0.9%입니다.", [0])], stop={"걸린 것": ["근거에 없음"]}), written([("네.", [])])])
def test_falls_back_and_says_nothing(monkeypatch, bad):
    said = []
    monkeypatch.setattr(doc_answer, "ask", bad)
    assert doc_answer.fee_reply("hana", cases.fee_answer("hana", "p2025", "신용"), "만기가 두 달 남았어요", [], on_say=said.append) is None and not said


def test_model_error_falls_back(monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("503")
    monkeypatch.setattr(doc_answer, "ask", broken)
    assert doc_answer.fee_reply("hana", cases.fee_answer("hana", "p2025", "신용"), "만기가 두 달 남았어요", []) is None


def test_more():
    assert not cases.more("2026년 2월에 받은 신용대출이요") and cases.more("2025년에 받았고 만기가 한 달 남았어요")


def test_situation_is_asked_only_for_loans():
    assert "mine" in task.request("수수료요", [], False, "대출")["questions"] and "mine" not in task.request("수수료요", [], False, "일반")["questions"]


def test_first_question_tells_until_when():
    assert "3년" in cases.fee_ask("hana").reply
