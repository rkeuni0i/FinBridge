"""답을 찾지 못했을 때, 말을 못 알아들은 것이면 상담원에게 넘기기 전에 한 번 되묻는다(2026-12-30 사용자 요청). 실제 모델은 부르지 않는다."""
import pytest

from test_task import app, fresh_attempts  # noqa: F401
import turn

NONE = {"답": "확인된 안내 자료가 없어 상담원에게 연결해 드리겠습니다.", "사실": [], "문서": {"은행": "하나은행"}, "상담원 연결": "즉시", "비용": 0}


@pytest.fixture
def lost(app, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app.doc_answer, "reply", lambda *a: dict(NONE))
    return app


def test_asks_once_then_connects(lost):
    r = lost.chat("대출 다 주고 싶어요.", "again-0001", "hana")
    assert r["reply"] == turn.CATCH and r["연결 까닭"] is None and r["상태"]["current"] == "대출"
    r = lost.chat("다 주고 싶어요.", "again-0001")
    assert r["reply"] == NONE["답"] and r["연결 까닭"]


def test_a_clear_question_without_an_answer_connects_at_once(lost):
    r = lost.chat("대출 승계가 되나요?", "again-0002", "hana")
    assert r["reply"] == NONE["답"] and r["연결 까닭"]


def test_general_without_material(lost):
    assert lost.chat("다 주고 싶어요.", "again-0003", "hana")["reply"] == turn.CATCH


def test_an_answer_is_never_replaced(app, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app.doc_answer, "reply", lambda *a: {**NONE, "답": "안내", "사실": [{"id": "x"}]})
    assert app.chat("대출 다 주고 싶어요.", "again-0004", "hana")["reply"] != turn.CATCH


def test_fraud_and_model_failure_connect_at_once(lost, monkeypatch):
    assert lost.chat("검사라는 사람한테 다 주고 싶어요", "again-0005", "hana")["reply"] != turn.CATCH
    monkeypatch.setattr(turn, "unclear", lambda *a: None)
    assert lost.chat("대출 다 주고 싶어요.", "again-0006", "hana")["연결 까닭"]
