"""고른 은행 것이 아닌 대출 상품을 물으면 상품 이름을 다시 묻는다(2026-12-30 사용자 의견). 실제 모델은 부르지 않는다."""
import pytest

from test_task import app, fresh_attempts  # noqa: F401
import elsewhere


@pytest.mark.parametrize("bank, text, want", [
    ("im", "우리원주택대출을 철회하고 싶어요.", "우리은행"), ("im", "우리 WON 주택대출 철회", "우리은행"), ("im", "우리은행 주택대출 서류는 언제까지 할 수 있어요?", "우리은행"),
    ("im", "KB스타 신용대출 이자요", "국민은행"), ("im", "하나원큐신용대출 철회", "하나은행"), ("hana", "쏠편한 직장인대출 연장", "신한은행"), ("hana", "농협 전세대출 연장", "농협은행"),
    ("hana", "신한은행에서 받은 대출이요", "신한은행"), ("im", "카카오뱅크 비상금대출 철회", "카카오뱅크"),
    ("woori", "우리원주택대출을 철회하고 싶어요.", None), ("im", "iM직장인 간편신용대출 철회", None), ("im", "신용대출 철회하고 싶어요", None), ("im", "보금자리론 철회", None), ("hana", "디딤돌대출 되나요", None),
    ("im", "우리은행 대출을 아이엠뱅크로 갈아타고 싶어요", None), ("im", "국민은행 대출을 갈아타고 싶어요", None), ("im", "국민은행 계좌로 대출 이자 내도 되나요", None),
    ("hana", "우리 집 담보로 대출 받을 수 있나요", None), ("hana", "우리 원래 받던 대출이요", None), ("hana", "제가 원하는 직장인대출이 있나요", None), ("hana", "우리원금대출", None)])
def test_owner(bank, text, want):
    assert elsewhere.owner(bank, text) == want


def test_no_own_product_is_turned_away():
    """은행마다 자기 상품 이름을 말하면 그대로 상담한다."""
    for name, bank in elsewhere.names().items():
        assert elsewhere.owner(bank, name + " 철회하고 싶어요") is None


def test_asks_again_then_gives_the_number(app, monkeypatch):  # noqa: F811
    seen = []
    monkeypatch.setattr(app.doc_answer, "reply", lambda *a: seen.append(a) or {"답": "안내", "사실": [{"id": "x"}], "문서": {"은행": "아이엠뱅크"}, "상담원 연결": "없음", "비용": 0})
    monkeypatch.setattr(app.doc_answer, "fixed_reply", lambda *a: pytest.fail("철회 안내가 먼저 나오면 안 된다"))
    sid = "elsewhere-01"
    r = app.chat("우리원주택대출을 철회하고 싶어요.", sid, "im")
    assert "우리은행 상품인 것 같습니다" in r["reply"] and r["reply"].endswith(elsewhere.AGAIN) and r["연결 까닭"] is None and r["상태"]["current"] == "대출"
    r = app.chat("우리원주택대출이요", sid)
    assert "우리은행에 문의해 주세요" in r["reply"] and app.task.banks()["banks"]["woori"]["tel"] in r["reply"] and r["연결 까닭"] is None and not seen
    assert app.chat("대출 서류가 궁금해요", sid)["reply"] == "안내"


def test_fraud_comes_first(app):  # noqa: F811
    assert "상품인 것 같습니다" not in app.chat("검사라는 사람이 우리원주택대출을 받으래요", "elsewhere-02", "im")["reply"]
