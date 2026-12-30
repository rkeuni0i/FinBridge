"""뜸을 들여 끊긴 말을 합치고, 용건이 늦게 드러나도 담당을 다시 정한다(2026-12-30 사용자 의견). 네트워크는 쓰지 않는다."""
import asyncio

import pytest

from test_task import app, fresh_attempts  # noqa: F401
from test_voice import TEXT, begin, done, heard, kinds, play, sound
import pause
import turn
import voice


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(pause, "WAIT", {"끊김": 0.1, "이어질 듯": 0.1})
    monkeypatch.setattr(pause, "AFTER_NUDGE", 0.1)
    monkeypatch.setattr(pause, "SPEAKING", 0.3)


@pytest.mark.parametrize("text, kind", [
    ("제가", "끊김"), ("대출을", "끊김"), ("제가 대출을...", "끊김"), ("어, 그게…", "끊김"), ("저기요", "끊김"), ("작년에 받은", "끊김"), ("제가 대출을 받았는데요, 음…", "이어질 듯"), ("대출을 받았는데", "이어질 듯"),
    ("앱으로 해 봤고", "이어질 듯"), ("대출을 갚으면", "이어질 듯"),
    ("네", None), ("네, 알겠습니다.", None), ("아니요", None), ("아 네", None), ("신용대출이요", None), ("신용대출", None), ("이자를 좀 낮출 수 있나 해서요.", None), ("제가 대출을 받았는데 이자를 낮출 수 있나요?", None),
    ("이체 한도", None), ("분실 신고", None), ("대출 문의", None), ("돈을 보냈어요", None), ("상담원 바꿔 주세요", None), ("2025년 3월", None), ("백만 원", None), ("여보세요", None)])
def test_which_words_are_unfinished(text, kind):
    assert pause.unfinished(text) == kind


def talk(*steps, human=False):
    """steps: 받아쓴 글, 쉬는 시간(초), "말 시작", 또는 함수(Talk). 답 만들기에 넘어간 말과 읽어 달라고 한 글을 돌려준다."""
    asked, sent = [], []

    async def go():
        async def nothing(_):
            pass

        async def to_model(x):
            if voice.READ in x:
                sent.append(x)
        t = voice.Talk(type("W", (), {"send": staticmethod(nothing)}), "s" * 8, lambda s: asked.append(s) or ({"고객 말": s}, TEXT), human)
        t.live = type("L", (), {"send": staticmethod(to_model)})
        for s in steps:
            if isinstance(s, float):
                await asyncio.sleep(s)
            elif callable(s):
                await s(t)
            else:
                if s == "말 시작":
                    t.spoke = voice.time.perf_counter()
                else:
                    await t.take(heard(s)[0])
        while t.tasks:
            await asyncio.sleep(0.01)
    asyncio.run(go())
    return asked, sent


def test_pieces_become_one_sentence():
    asked, sent = talk("제가", 0.03, "대출을", 0.03, "받았는데 이자를 낮출 수 있나요?")
    assert asked == ["제가 대출을 받았는데 이자를 낮출 수 있나요?"] and len(sent) == 1   # 중간에 답하지 않는다


def test_waits_while_the_customer_is_speaking_again():
    asked, _ = talk("대출을 받았는데", 0.05, "말 시작", 0.2, "이자를 낮출 수 있나요?")
    assert asked == ["대출을 받았는데 이자를 낮출 수 있나요?"]


def test_ear_tells_speech_from_noise():
    import array
    import math
    tone = lambda a, n: [array.array("h", (int(a * math.sin(i / 5)) for i in range(640))).tobytes()] * n  # noqa: E731
    ear = pause.Ear()
    assert not any(ear.hears(x) for x in tone(60, 50)) and any(ear.hears(x) for x in tone(4000, 10))
    assert not any([ear.hears(x) for x in tone(60, 20)][8:]) and not any(ear.hears(x) for x in tone(8000, 2)) and not ear.hears(b"")


def test_silence_after_a_piece():
    asked, sent = talk("제가")
    assert asked == [] and pause.NUDGE in sent[0]   # 용건이 없으면 상담 진행 모듈에 보내지 않는다
    assert talk("제가", 0.4, "연체이자가 궁금해요")[0] == ["제가 연체이자가 궁금해요"]
    assert talk("대출을")[0] == ["대출을"] and talk("카드를 잃어버렸는데요")[0] == ["카드를 잃어버렸는데요"]   # 기다려도 말이 없으면 들은 데까지 처리한다


def test_finished_words_are_not_delayed(monkeypatch):
    monkeypatch.setattr(pause, "WAIT", {"끊김": 9, "이어질 듯": 9})
    assert talk("금리인하요구권이 뭐예요?")[0] == ["금리인하요구권이 뭐예요?"]


def test_a_person_hears_pieces_at_once():
    assert talk("제가", "대출을", human=True)[0] == ["제가", "대출을"]

    async def taken(t):
        t.human = True
    assert talk("제가", 0.03, taken)[0] == ["제가"]


def judged(cat, new, conf=.99):
    pick = {"category": cat, "relation": "new" if new >= .5 else "continue", "fraud": "none", "human": "not_asking", "advice": "not_asking", "urgency": "normal", "stated": "not_yet"}
    a = {k: {"choice": v, "confidence": conf, "probabilities": {v: .99}} for k, v in pick.items()}
    a["relation"]["probabilities"] = {"new": new, "continue": 1 - new}
    return {"answers": a}


def test_topic_revealed_late_moves_to_the_right_agent():
    s = turn.State(asked=True, history=[{"role": "고객", "text": "여보세요"}])
    first = judged("general", 0)
    del first["answers"]["relation"]
    d = turn.decide(s, first)
    turn.apply(s, "제가", d)
    assert s.current == "일반" and s.vague
    d = turn.decide(s, judged("loan", .16))   # 12-30 실제 상담의 값: 새 용건 0.16, 대출 0.99
    turn.apply(s, "대출 이자를 낮출 수 있나요?", d)
    assert s.current == "대출" and not s.vague
    assert turn.decide(s, judged("general", .16))["category"] == "대출"   # 용건을 안 뒤에는 이어지는 말로 담당을 바꾸지 않는다


def test_known_general_topic_stays():
    s = turn.State(current="일반", history=[{"role": "고객", "text": "잔액이요"}])
    assert turn.decide(s, judged("loan", .16))["category"] == "일반"


def test_general_without_a_task_lets_go(app):  # noqa: F811
    r = app.chat("제가 뭘 좀 받았는데", "vague-0001", "hana")
    assert r["상태"]["current"] == "일반" and r["상태"]["vague"]
    assert app.chat("이체 한도 100만원으로 낮춰 주세요", "vague-0002", "hana")["상태"]["vague"] is False
