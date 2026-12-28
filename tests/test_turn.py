"""상위 판단의 약속(rebuild/core/turn.py)과 입력 보호. 모델은 부르지 않고 가짜 답을 넣는다."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "rebuild" / "core"), str(ROOT / "rebuild" / "eval")]
import top4_kb  # noqa: E402
import turn  # noqa: E402
from protect import protect, protect_next  # noqa: E402


def ans(cat="general", conf=0.9, fraud=0.0, human=0.0, new=None, said=None, urgency="normal", advice=0.0, follow=None):
    a = {"category": {"choice": cat, "confidence": conf, "probabilities": {cat: conf, "loan" if cat != "loan" else "card": 1 - conf}},
         "fraud": {"choice": "none", "probabilities": {"suspected": fraud}}, "advice": {"choice": "asks", "probabilities": {"asks": advice}}, "human": {"choice": "not_asking", "probabilities": {"asks": human}},
         "urgency": {"choice": urgency}}
    if new is not None:
        a["relation"] = {"choice": "continue", "probabilities": {"new": new}}
    if follow is not None:
        a["after_visit"] = {"choice": "follow", "probabilities": {"follow": follow}}
    if said is not None:
        a["stated"] = {"choice": "said", "probabilities": {"said": said}}
    return {"answers": a}


def test_followup_keeps_current_agent():
    st = turn.State(current="대출", history=[{"role": "고객", "text": "x"}])
    assert turn.decide(st, ans("general", new=0.1))["category"] == "대출"


def test_new_topic_changes_agent():
    st = turn.State(current="대출", history=[{"role": "고객", "text": "x"}])
    assert turn.decide(st, ans("card", new=0.9))["category"] == "카드"


@pytest.mark.parametrize("current", [None, "대출", "카드", "일반"])
def test_fraud_wins_everywhere(current):
    st = turn.State(current=current)
    kw = {"new": 0.0} if current else {"said": 0.0}
    d = turn.decide(st, ans("general", fraud=0.95, **kw))
    assert (d["action"], d["category"]) == ("담당", "사기")


def test_advice_question_visits_fraud_and_returns():
    st = turn.State(current="대출", history=[{"role": "고객", "text": "x"}])
    d = turn.decide(st, ans(fraud=0.4, advice=0.9, new=0.9, urgency="urgent"))
    assert (d["category"], d["visit"], d["urgency"]) == ("사기", True, "일반")
    turn.apply(st, "보이스피싱 예방은요", d)
    assert (st.current, st.visiting, st.visited) == ("대출", "사기", ["사기(잠깐)"])
    assert "after_visit" in turn.request(st, "그건 어디서 신청해요")[1]
    again = turn.decide(st, ans(new=0.0, follow=0.9))
    assert again["category"] == "사기" and again["visit"]
    back = turn.decide(st, ans(new=0.0, follow=0.1))
    turn.apply(st, "이제 연장 진행해 주세요", back)
    assert back["category"] == "대출" and st.current == "대출" and st.visiting is None


def test_real_suspicion_transfers_even_with_advice_question():
    st = turn.State(current="카드", history=[{"role": "고객", "text": "x"}])
    d = turn.decide(st, ans(fraud=0.9, advice=0.9, new=0.0))
    turn.apply(st, "x", d)
    assert not d.get("visit") and st.current == "사기"


def test_advice_as_first_words_goes_to_fraud():
    assert turn.decide(turn.State(), ans(advice=0.9, said=1.0))["category"] == "사기"


def test_asks_only_once():
    st = turn.State()
    d = turn.decide(st, ans(said=0.0))
    assert d["action"] == "되묻기"
    turn.apply(st, "여보세요", d)
    assert st.asked and st.current is None
    assert turn.decide(st, ans(said=0.0))["category"] == "일반"


def test_ambiguous_category_asks_with_two_candidates():
    d = turn.decide(turn.State(), ans("card", conf=0.4, said=1.0))
    assert d["action"] == "되묻기" and len(d["후보"]) == 2 and "카드" in turn.ask_text(d)


def test_human_request_always_connects():
    st = turn.State(current="대출", history=[{"role": "고객", "text": "x"}])
    assert turn.decide(st, ans(new=0.0, human=0.9))["action"] == "상담원"
    assert turn.decide(turn.State(), ans(said=0.0, human=0.9))["action"] == "상담원"


def test_model_failure_keeps_current(monkeypatch):
    def fail(*a, **k):
        raise RuntimeError("429")
    monkeypatch.setattr(turn.decision_top4, "send", fail)
    st = turn.State(current="사기", history=[{"role": "고객", "text": "x"}])
    d = turn.decide(st, turn.judge(st, "언제 돌려받아요?"))
    assert (d["category"], d["urgency"]) == ("사기", "확인 필요")


def test_urgency_never_goes_down():
    st = turn.State()
    turn.apply(st, "a", {"action": "담당", "category": "카드", "urgency": "긴급"})
    turn.apply(st, "b", {"action": "담당", "category": "카드", "urgency": "일반"})
    assert st.urgency == "긴급" and st.visited == ["카드"]


def test_model_only_sees_masked_text():
    text, counts = protect("제 번호는 010-1234-5678이고 카드는 1234-5678-9012-3456이에요")   # 만들어 낸 번호
    assert counts == {"전화번호": 1, "카드번호": 1}
    inp, _ = turn.request(turn.State(), text)
    assert not any(ch.isdigit() for ch in inp)


def test_config_option_names_are_strings():
    turn.cfg()


def test_priority_groups_loan_and_card():
    r = top4_kb.priority_rank()
    assert r["사기"] < r["대출"] == r["카드"] < r["일반"]


def test_number_sent_in_pieces_is_masked():
    assert protect_next("010", "1234요") == "[번호]요"
    assert protect_next("[번호]요", "5678이요") == "[번호]이요"
    assert protect_next("공일공이요", "일이삼사요") == "[번호]요"
    assert protect_next("한도 낮춰 주세요", "5678이요") == "5678이요"   # 앞말이 번호 조각이 아니다
    assert protect_next("2번이요", "300만 원이요") == "300만 원이요"
    assert protect_next("010", "5000000") == "5000000"
