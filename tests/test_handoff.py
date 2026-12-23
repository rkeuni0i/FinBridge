"""상담원 인계: 넘긴 까닭, 남은 질문, 개인정보가 들어가지 않는지."""
import json

import pytest

from test_task import ID, ME, app, check, fresh_attempts  # noqa: F401
import handoff

ST = {"current": "대출", "urgency": "일반", "visited": ["대출"]}


def t(말, **k):
    return {"시각": "2026-12-23T10:00:00", "고객": 말, "상담": "답", "쓴 사실": [], "처리": "담당", "상태": ST, "연결 까닭": None, "본인 확인": False, "틀린 횟수": 0, "은행": "하나은행", **k}


def test_no_handoff_no_card():
    assert handoff.build([t("금리 알려주세요")]) is None


def test_left_and_told_are_split():
    h = handoff.build([t("수수료는요", **{"쓴 사실": ["a"]}), t("서류는요", **{"연결 까닭": "은행 공식 문서에서 답을 찾지 못함"}), t("상담원 바꿔주세요", **{"연결 까닭": handoff.ASKED})])
    assert [x["질문"] for x in h["남은 질문"]] == ["서류는요"] and [x["질문"] for x in h["안내한 내용"]] == ["수수료는요"]
    assert h["까닭"][0] == handoff.ASKED and h["본인 확인"] == "하지 않음" and h["은행"] == "하나은행"


def test_old_records_say_unknown():
    x = t("말", 처리="상담원")
    for k in ("연결 까닭", "본인 확인", "틀린 횟수", "은행"):
        del x[k]
    h = handoff.build([x])
    assert h["까닭"] == [handoff.OLD] and h["본인 확인"] == "기록 없음" and h["은행"] is None


@pytest.mark.parametrize("d,a,first,want", [
    ({}, {"사실": [], "문서": {}, "상담원 연결": "즉시"}, False, None),
    ({}, {"사실": [], "문서": {"은행": "x"}, "상담원 연결": "즉시"}, False, "찾지 못함"),
    ({}, {"사실": [1], "문서": {"은행": "x"}, "상담원 연결": "즉시"}, False, "일부"),
    ({}, {"사실": [1], "문서": {"은행": "x"}, "상담원 연결": "없음"}, False, None),
    ({}, {"사실": [1], "상담원 연결": "즉시"}, False, "사기 상황"),
    ({}, {"사실": [1], "상담원 연결": "안내 후"}, False, None),
    ({"visit": True}, {"사실": [1], "상담원 연결": "즉시"}, False, None),
    ({}, None, False, "아직 없음"),
])
def test_reasons(app, d, a, first, want):  # noqa: F811
    got = app.handoff_why({"action": "담당", "category": "대출", **d}, None, a, first)
    if want is None and a and not a["사실"]:
        want = "맞는 안내가 없음"
    assert got is None if want is None else want in got


def test_unsaid_document_failure_is_not_a_handoff(app):  # noqa: F811
    done = app.task.Result("방문하셔야 합니다.", action="안내")
    a = {"사실": [], "문서": {"은행": "x"}, "상담원 연결": "즉시"}
    assert app.handoff_why({"action": "담당", "category": "대출"}, done, a, False) is None


def test_failed_identity_reaches_the_agent_without_numbers(app):  # noqa: F811
    sid, bad = "hand-0001", {**ME, "pin": "0000"}
    app.chat("어제 들어온 50만 원 누가 보냈어요", sid)
    h = None
    for _ in range(app.task.MAX_FAILS):
        app.verify(sid, ME)
        h = app.verify(sid, bad)["인계"]
    assert "본인 확인" in h["까닭"][0] and h["본인 확인"].startswith("하지 못함") and "멈춤" in h["남은 질문"][0]["질문"]
    text = json.dumps(h, ensure_ascii=False)
    assert ME["name"] not in text and ME["account"] not in text and "박예시" not in text


def test_not_mine_transaction_reaches_the_agent(check):  # noqa: F811
    c = check()
    c.say("모르는 돈이 빠져나갔어요")
    c.identify()
    h = c.say("모르는 거래예요", check="not_mine")["인계"]
    assert "본인 거래로 확인되지 않음" in h["까닭"][0] and h["본인 확인"].startswith("마침") and h["긴급도"] == "긴급"
    text = json.dumps(h, ensure_ascii=False)
    assert "김가상" not in text and ID["김가상"][0] not in text and "원, " not in text


def test_partly_answered_question_is_left_for_the_agent():
    h = handoff.build([t("마감 시간과 이자는요", **{"쓴 사실": ["a"], "일부만 답함": True}), t("네 연결해 주세요", **{"연결 까닭": handoff.ASKED})])
    assert h["남은 질문"] == [{"질문": "마감 시간과 이자는요", "까닭": handoff.PART, "일부 안내": True}] and len(h["안내한 내용"]) == 1
    assert handoff.build([t("마감 시간은요", **{"일부만 답함": True})]) is None   # 연결하지 않았으면 인계도 없다


@pytest.mark.parametrize("text,ok", [("아니요 괜찮아요", True), ("괜찮습니다", True), ("아니요, 됐어요 감사합니다", True), ("아니요 금리가 궁금해요", False), ("괜찮은 상품 있나요", False), ("네", False), ("아니 왜 안 되는데요", False)])
def test_only_a_plain_no_declines(app, text, ok):  # noqa: F811
    assert bool(app.NO.fullmatch(text)) is ok


def test_declining_the_offer_ends_quietly(app, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app.doc_answer, "reply", lambda *a: {"답": "마감 시간은 상담원에게 확인하셔야 합니다.", "사실": [{"id": "x"}], "문서": {"은행": "하나은행"}, "상담원 연결": "안내 후", "비용": 0})
    sid = "decline-0001"
    assert app.chat("대출 가상계좌 마감이요", sid, "hana")["reply"].endswith(app.doc_answer.OFFER)
    r = app.chat("아니요 괜찮아요", sid)
    assert r["reply"].startswith("네, 알겠습니다") and r["인계"] is None and r["상태"]["current"] == "대출"


def test_declining_also_works_after_a_blocked_answer(app, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app.doc_answer, "reply", lambda *a: {"답": "연 3%를 더합니다. " + app.doc_answer.REST, "사실": [{"id": "x"}], "문서": {"은행": "하나은행"}, "상담원 연결": "즉시", "비용": 0})
    app.chat("대출 연체이자요", "decline-0002", "hana")
    r = app.chat("아니요 괜찮아요", "decline-0002")
    assert r["reply"].startswith("네, 알겠습니다") and r["연결 까닭"] is None
