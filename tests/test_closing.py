"""마무리하는 말에 상담원을 연결하지 않고 더 문의할 것이 있는지 묻는다(2026-12-30 사용자 요청). 실제 모델은 부르지 않는다."""
import pytest

from test_task import app, fresh_attempts  # noqa: F401
import closing

HARM = "혹시 이미 돈을 보내셨나요?"
ANSWER = "중도상환수수료율은 아래 표와 같습니다."
say = lambda text, last=ANSWER, waiting=False: closing.reply(text, last, waiting, HARM)  # noqa: E731


@pytest.mark.parametrize("text", ["네, 알겠습니다.", "네.", "넵", "아 네 감사합니다", "네, 설명 감사합니다.", "알겠어요 고마워요", "아, 그렇군요.", "네 잘 알겠습니다", "설명해 주셔서 감사합니다"])
def test_acknowledging_asks_for_more(text):
    assert say(text) == closing.MORE_AFTER


@pytest.mark.parametrize("text", ["네, 알겠는데 서류는요?", "알겠습니다 그럼 서류는 뭐가 필요해요", "감사한데 하나만 더요", "네 신용대출이요", "그럼 전세는요?", "이해가 안 돼요", "네, 이체 한도 낮춰 주세요", "없어요", "아니요", "상담원 연결해 주세요", "알겠습니다만 이자가 너무 높아요", "돈을 보냈어요", "잘 안 돼요", "이제", ""])
def test_other_words_are_left_to_the_model(text):
    assert say(text) is None


@pytest.mark.parametrize("text", ["아니요", "없어요", "아니요, 없습니다.", "네, 감사합니다", "더 문의할 건 없어요", "괜찮아요 감사합니다", "이제 됐어요", "그게 다예요"])
def test_ends_after_asking_for_more(text):
    assert say(text, closing.MORE_AFTER) == closing.BYE


def test_yes_to_more_and_goodbye():
    assert say("네", closing.MORE_AFTER) == "네, 말씀해 주세요."
    assert say("아니요 금리가 궁금해요", closing.MORE_AFTER) is None and say("네, 있어요. 연체이자요", closing.MORE_AFTER) is None
    assert say("네 수고하세요") == closing.BYE


def test_questions_we_asked_are_not_closed():
    assert say("네", "언제 받으신 대출인가요?") is None
    assert say("네, 알겠습니다", "답입니다. 상담원에게 연결해 드릴까요?") is None and say("네", "상담원에게 연결해 드릴까요?") is None


def test_waiting_for_a_person_and_harm():
    assert say("네, 알겠습니다", "상담원에게도 바로 연결해 드리겠습니다.", True) == closing.WAIT and say("네", waiting=True) == closing.WAIT
    again = say("네, 알겠습니다", "안내. " + HARM)
    assert again == closing.ONCE + HARM and say("네, 알겠습니다", again) == closing.MORE_AFTER   # 한 번만 다시 묻는다


def test_whole_chat(app, monkeypatch):  # noqa: F811
    seen = []
    monkeypatch.setattr(app.doc_answer, "reply", lambda *a: seen.append(a) or {"답": ANSWER, "사실": [{"id": "x"}], "문서": {"은행": "하나은행"}, "상담원 연결": "없음", "비용": 0})
    sid = "closing-0001"
    assert app.chat("대출 가상계좌 마감이요", sid, "hana")["reply"] == ANSWER
    calls = len(seen)
    r = app.chat("네, 알겠습니다.", sid)
    assert r["reply"] == r["읽을 말"] == closing.MORE_AFTER and r["연결 까닭"] is None and r["인계"] is None and r["상태"]["current"] == "대출"
    r = app.chat("아니요, 없어요", sid)
    assert r["reply"] == closing.BYE and r["연결 까닭"] is None and len(seen) == calls   # 문서를 찾지 않는다
    assert app.chat("대출 서류가 궁금해요", sid)["reply"] == ANSWER   # 마친 뒤에도 이어서 물을 수 있다


def test_consent_is_not_closing(app):  # noqa: F811
    r = app.chat("이체 한도 100만원으로 낮춰 주세요", "closing-0002", "hana")
    assert r["업무"]["입력창"]
    assert closing.MORE not in app.chat("네, 알겠습니다", "closing-0002")["reply"]
