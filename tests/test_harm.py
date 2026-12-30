"""예방·신고 방법만 물은 고객에게 이미 피해가 있는지 묻고, 그렇다고 하면 바로 상담원에게 넘긴다(2026-12-29 사용자 결정). 실제 모델은 부르지 않는다."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "rebuild" / "core"), str(ROOT / "rebuild" / "app"), str(ROOT / "rebuild")]
import agent  # noqa: E402
import cases  # noqa: E402
import doc_answer  # noqa: E402
import task  # noqa: E402


@pytest.fixture
def model(monkeypatch):
    say = {"answer": "안내입니다.", "facts": ["report_numbers.1"], "harm": "모름"}
    monkeypatch.setattr(agent, "gemini", lambda *a, **k: {"text": json.dumps(say, ensure_ascii=False), "모델": "시험", "초": 0.0, "입력": 1, "출력": 1, "api": "시험", "비용": 0.0})
    return say


@pytest.mark.parametrize("fact, harm, handoff, tail", [
    ("report_numbers.1", "모름", "없음", agent.HARM), ("impersonation.1", "모름", "안내 후", agent.HARM), ("loan_scam.1", "없음", "안내 후", doc_answer.OFFER),
    ("police_online_report.1", "없음", "없음", ""), ("report_numbers.1", "있음", "즉시", "상담원에게 바로 연결해 드리겠습니다."),
    ("id_exposed.1", "모름", "즉시", ""), ("self_compensation.1", "모름", "즉시", ""), ("unknown_loan.1", "모름", "안내 후", ""), ("block_loans.1", "모름", "없음", "")])
def test_question(model, fact, harm, handoff, tail):
    model.update(facts=[fact], harm=harm)
    r = agent.answer("사기", "질문", [])
    assert (r["상담원 연결"], r["끝말"]) == (handoff, tail)


def test_urgent_fact_wins_and_ask_once(model):
    model["facts"] = ["report_numbers.1", "transferred_to_scammer.1"]
    assert agent.answer("사기", "질문", [])["끝말"] == ""
    model["facts"] = ["report_numbers.1"]
    assert agent.answer("사기", "질문", [{"role": "상담", "text": "안내. " + agent.HARM}])["끝말"] == ""


@pytest.mark.parametrize("text, yes, no", [
    ("네", 1, 0), ("네, 돈을 보냈어요", 1, 0), ("방금 돈 보냈어요", 1, 0), ("신분증을 보내 줬어요", 1, 0), ("비밀번호 알려 줬어요", 1, 0), ("이미 했어요", 1, 0),
    ("아니요", 0, 1), ("아니요, 아직이요", 0, 1), ("아직 안 보냈어요", 0, 1), ("없어요", 0, 1), ("아니요 그런 적 없어요", 0, 1),
    ("돈은 안 보냈는데 신분증은 보냈어요", 0, 0), ("네, 그런데 안전계좌가 뭐예요?", 0, 0), ("신분증은 왜요?", 0, 0), ("돈을 보내라고 하던데요", 0, 0), ("네 감사합니다", 0, 0)])
def test_reading_the_answer(text, yes, no):
    assert bool(agent.HARM_YES.fullmatch(text) and not agent.HARM_NO.search(text)) == bool(yes)
    assert bool(agent.HARM_NO.fullmatch(text)) == bool(no)


def test_shinhan_rate_note_only_when_needed():
    note = cases.cfg()["fee_when"]["shinhan"]["note"]["s"]
    ask = lambda text: cases.hear(task.Work(bank="shinhan"), "shinhan", text)
    said = ask("2026년 2월에 받은 6개월 변동금리 신용대출 중도상환해약금 알려 주세요")
    assert note in said.reply and note not in json.dumps(said.view, ensure_ascii=False)
    plain = ask("2026년 2월에 받은 신용대출 중도상환해약금 알려 주세요")
    assert note not in plain.reply and note in json.dumps(plain.view, ensure_ascii=False)
    home = ask("2026년 2월에 받은 변동금리 주택담보대출 중도상환해약금 알려 주세요")
    assert note not in home.reply + json.dumps(home.view, ensure_ascii=False)
    w = task.Work(bank="shinhan", ask=plain.ask)
    assert cases.hear(w, "shinhan", "저는 6개월마다 금리가 바뀌는 변동금리예요").reply == note
    assert cases.hear(w, "shinhan", "변동금리가 뭐예요?") is None
    first = cases.begin("shinhan", "prepay", "변동금리 신용대출 중도상환해약금이 궁금해요")
    assert note in cases.hear(task.Work(bank="shinhan", ask=first.ask), "shinhan", "2026년 2월이요").reply
