"""음성 상담: 음성 모델이 읽을 글에서 벗어나거나 스스로 말한 소리가 고객에게 가지 않는지 본다. 네트워크는 쓰지 않는다."""
import asyncio
import base64
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rebuild" / "app"))
import agent  # noqa: E402
import task  # noqa: E402
import voice  # noqa: E402

TEXT = "연체이자율은 대출금리에 연 3%를 더해 적용하고, 최고 연 12%입니다."


@pytest.mark.parametrize("said,bad", [
    ("연체이자율은 대출금리에 연 3%를", False), ("연체이자율은 대출금리에 연 3%를 더해 적용하고, 최고 연 1", False), (TEXT, False),
    ("연체이자율은 대출금리에 연 5%를", True), (TEXT + " 그리고 요즘 금리는 보통 이 정도 수준이니 참고하시고 다른 은행과도 비교해 보세요.", True)])
def test_straying_is_caught_while_reading(said, bad):
    assert voice.strayed(said, TEXT) is bad


def test_faithful_needs_every_number_and_nearly_every_word():
    assert voice.faithful(TEXT.replace(",", "").replace(".", ""), TEXT)
    assert not voice.faithful(TEXT.replace("최고 연 12%", "최고 연"), TEXT)
    assert not voice.faithful("연 3%, 연 12%입니다.", TEXT)
    assert voice.faithful("1억 원을 넘으면 1,000만원입니다", "1억 원을 넘으면 1000만 원입니다.")


@pytest.mark.parametrize("host,origin,ok", [
    ("127.0.0.1:8776", "http://127.0.0.1:8766", True), ("localhost:8776", "http://localhost:8766", True), ("127.0.0.1:8776", None, False),
    ("127.0.0.1:8776", "http://evil.example", False), ("127.0.0.1:8776", "http://localhost:3000", False), ("evil.example:8776", "http://localhost:8766", False)])
def test_only_our_page_may_connect(host, origin, ok):
    assert voice.allowed({"Host": host, "Origin": origin}, 8766) is ok


def begin():
    return [{"type": "response.created"}]


def sound(b, said=None):
    return ([{"type": "response.output_audio_transcript.delta", "delta": said}] if said else []) + [{"type": "response.output_audio.delta", "delta": base64.b64encode(b).decode()}]


def heard(text):
    return [{"type": "conversation.item.input_audio_transcription.completed", "transcript": text}]


def done(status="completed"):
    return [{"type": "response.done", "response": {"status": status}}]


def play(*parts, ask=lambda t: ({"reply": TEXT, "고객 말": t}, TEXT), human=False, after=None):
    """모델이 보낸 일들을 차례로 넣고, 고객에게 간 것과 모델에 읽어 달라고 보낸 글을 돌려준다."""
    out, sent = [], []

    async def go():
        async def to_customer(x):
            out.append(x if isinstance(x, bytes) else json.loads(x))

        async def to_model(x):
            x = json.loads(x)
            if x["type"] == "conversation.item.create":
                sent.append(x["item"]["content"][0]["text"])
        t = voice.Talk(N(send=to_customer), "s" * 8, ask, human)
        t.live = N(send=to_model)
        for part in parts:
            for e in part:
                await t.take(e)
                while t.tasks:
                    await asyncio.sleep(0.005)
        if after:
            await after(t)
    asyncio.run(go())
    return out, sent


def kinds(out):
    return [x["type"] for x in out if isinstance(x, dict)]


def test_answer_is_read_to_the_customer():
    out, sent = play(heard("연체하면요?"), begin(), sound(b"1234", TEXT), done())
    assert sent == [f"{voice.READ} {TEXT}"] and b"1234" in out and kinds(out) == ["thinking", "done", "listening"]


def test_what_the_model_says_by_itself_never_reaches_the_customer():
    out, _ = play(begin(), sound(b"self", "요즘 금리는 5%쯤입니다"), done(), heard("금리가 얼마예요?"))
    assert b"self" not in out
    out, sent = play(heard("금리가 얼마예요?"), begin(), sound(b"self", "죄송합니다. 다시 말씀해 주세요"), done(), begin(), sound(b"ours", TEXT), done())
    assert b"self" not in out and b"ours" in out and len(sent) == 2   # 다른 말을 하면 다시 읽어 달라고 한다


def test_sound_without_a_transcript_is_not_played():
    out, sent = play(heard("연체하면요?"), *[x for _ in range(3) for x in (begin(), sound(b"1234"), done())])
    assert b"1234" not in out and len(sent) == 3 and kinds(out)[-2:] == ["silent", "listening"]


def test_wrong_number_cuts_the_sound():
    out, _ = play(heard("연체하면요?"), begin(), sound(b"good", "연체이자율은 대출금리에 "), sound(b"bad!", "연 5%를 더해"), sound(b"more", " 적용"), done())
    assert b"good" in out and b"bad!" not in out and b"more" not in out and "stop" in kinds(out) and "warn" in kinds(out)


def test_customer_can_interrupt():
    out, _ = play(heard("연체하면요?"), begin(), sound(b"good", TEXT[:20]), [{"type": "input_audio_buffer.speech_started"}], sound(b"late", TEXT[20:]), done("cancelled"))
    assert "stop" in kinds(out) and b"late" not in out


def test_ai_is_silent_after_a_person_takes_over():
    out, sent = play(heard("네, 여보세요"), ask=lambda t: ({"고객 말": t}, None), human=True)
    assert not sent and kinds(out) == ["told"]

    async def handover(t):
        await t.read(TEXT)
        await t.hand(True)
        await t.read("이 글은 읽지 않는다")
        await t.hand(False, "다시 도와드리겠습니다.")
    out, sent = play(after=handover)
    assert sent == [f"{voice.READ} {TEXT}", f"{voice.READ} 다시 도와드리겠습니다."] and kinds(out) == ["human", "human"]


def test_staff_and_customer_hear_each_other(monkeypatch):
    """상담원 소리는 고객에게, 고객 소리는 상담원에게 간다. 모델과 끊겨도 통화는 이어진다."""
    class Wire:
        def __init__(self, *xs):
            self.xs, self.got = list(xs), []

        def __aiter__(self):
            return self

        async def __anext__(self):
            if not self.xs:
                await asyncio.sleep(0.05)
                raise StopAsyncIteration
            await asyncio.sleep(0)
            return self.xs.pop(0)

        async def send(self, x):
            self.got.append(x)

    def broken():
        raise OSError("연결 안 됨")
    monkeypatch.setattr(voice, "dial", broken)
    customer, staff = Wire(b"from customer"), Wire(b"from staff")

    async def go():
        async def cut(_):
            raise voice.ConnectionClosed(None, None)
        t = voice.Talk(customer, "s" * 8, None, True)
        t.live = N(send=cut)
        monkeypatch.setitem(voice._open, t.sid, t)
        await asyncio.gather(voice.staff_line(staff, t.sid, None), t.mic())
    asyncio.run(go())
    assert b"from staff" in customer.got and b"from customer" in staff.got
    assert "s" * 8 not in voice._staff


def test_looked_up_values_are_not_given_to_the_voice_model():
    said = agent.unspoken(task.Result("보통예금의 잔액은 1,234,567원입니다.", safe="본인 확인을 마치고 잔액을 안내함"))
    assert said == voice.SCREEN and not any(c.isdigit() for c in said)
    assert "상담원" in agent.unspoken(task.Result("…", safe="…", action="상담원"))


def test_a_reading_is_recognised_by_its_beginning():
    assert voice.ours("연체", TEXT) is None and voice.ours("연체이자율은", TEXT) and not voice.ours("죄송합니다", TEXT)


def test_only_answers_to_spoken_words_use_the_voice_model(monkeypatch):
    models, used = agent.judge_mod.models(), []
    monkeypatch.setattr(agent.live, "status", lambda sid: "AI")
    monkeypatch.setattr(agent, "settle", lambda *a: used.append(("추천 답변", agent.answer_model())))
    monkeypatch.setattr(agent, "for_customer", lambda out: {})
    monkeypatch.setattr(agent.doc_answer, "reply", lambda *a: used.append(("문서 답", agent.answer_model())))

    def chat(text, sid, bank_id):
        used.append(("답", agent.answer_model()))
        agent.Early("대출", "hana", text, []).job.result()   # 다른 스레드에서 만드는 답
        if text == "오류":
            raise RuntimeError("시험용")
        return {"고객 말": text, "읽을 말": text}
    monkeypatch.setattr(agent, "chat", chat)
    spoken, written = models["answer_voice"]["model"], models["answer"]["model"]
    assert spoken != written
    agent.voice_ask("s" * 8, "hana", "안녕하세요")
    assert used == [("답", spoken), ("문서 답", spoken), ("추천 답변", written)]
    agent.voice_ask("s" * 8, "hana", "오류")
    assert agent.answer_model() == written


def test_the_mark_is_shared_when_agent_is_loaded_twice():
    """서버로 켜면 agent.py가 __main__과 agent로 두 번 올라간다. 문서 답은 agent 쪽에서 만든다."""
    spec = importlib.util.spec_from_file_location("agent_as_main", agent.__file__)
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    by = main.voice.by_voice.set(True)
    try:
        assert agent.answer_model() == main.answer_model() == agent.judge_mod.models()["answer_voice"]["model"]
    finally:
        main.voice.by_voice.reset(by)


def test_greeting_is_kept_and_played_at_once(monkeypatch, tmp_path):
    monkeypatch.setattr(voice, "ROOT", tmp_path)
    monkeypatch.setattr(voice, "model", lambda: "시험")
    hello = voice.HELLO.format(bank="하나은행")
    assert hello.startswith("안녕하세요. 하나은행 AI 상담원입니다.")

    async def first(t):
        assert not await t.greet(hello)
        await t.read(hello)
        for part in (begin(), sound(b"12", hello[:20]), sound(b"34", hello[20:]), done()):
            for e in part:
                await t.take(e)
    out, sent = play(after=first)
    assert b"12" in out and len(sent) == 1

    async def second(t):
        assert await t.greet(hello)
        t.greeting += 5
        await t.take({"type": "input_audio_buffer.speech_started"})
    out, sent = play(after=second)
    assert out[0] == b"1234" and not sent and kinds(out) == ["stop"]   # 모델을 기다리지 않고 틀고, 고객이 말하면 멈춘다


def test_a_wrong_greeting_is_not_kept(monkeypatch, tmp_path):
    monkeypatch.setattr(voice, "ROOT", tmp_path)
    monkeypatch.setattr(voice, "model", lambda: "시험")
    hello = voice.HELLO.format(bank="하나은행")

    async def go(t):
        await t.greet(hello)
        await t.read(hello)
        for part in (begin(), sound(b"12", hello[:30]), done()):
            for e in part:
                await t.take(e)
    play(after=go)
    assert not voice.hello_file(hello).exists()


def test_pressing_a_button_stops_the_reading_and_reads_the_new_answer():
    new = "우리 사잇돌 중금리대출은 최대 2천만 원까지 받으실 수 있습니다."

    async def press(t):
        await t.read(TEXT)
        for e in begin() + sound(b"old1", TEXT[:20]):
            await t.take(e)
        await t.read("줄 서 있던 글")
        await t.quiet()
        await t.read(new)
        for e in sound(b"old2", TEXT[20:]) + done("completed") + begin() + sound(b"new1", new) + done():   # 멈춘 뒤에 온 앞 안내의 소리는 버린다
            await t.take(e)
    out, sent = play(after=press)
    assert b"old1" in out and b"old2" not in out and b"new1" in out and kinds(out) == ["stop", "listening"]
    assert sent == [f"{voice.READ} {TEXT}", f"{voice.READ} {new}"]


def test_an_answer_in_the_making_is_not_read_after_a_button():
    async def press(t):
        t.ask = lambda s: __import__("time").sleep(0.1) or ({"고객 말": s}, TEXT)
        t.spawn(t.heard("연체하면요?"))
        await asyncio.sleep(0.03)
        await t.quiet()
        while t.tasks:
            await asyncio.sleep(0.01)
    out, sent = play(after=press)
    assert not sent and "done" in kinds(out)   # 화면에는 남는다


def test_greetings_are_made_before_the_first_call(monkeypatch, tmp_path):
    monkeypatch.setattr(voice, "ROOT", tmp_path)
    monkeypatch.setattr(voice, "model", lambda: "시험")
    hello, dialed = voice.HELLO.format(bank="하나은행"), []

    class Live:
        def __init__(self, said):
            self.out = [json.dumps(e) for e in sound(b"12", said) + [{"type": "response.done"}]]

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        async def send(self, m):
            pass

        async def __aiter__(self):
            for m in self.out:
                yield m
    monkeypatch.setattr(voice, "dial", lambda: dialed.append(1) or Live("다른 말"))
    asyncio.run(voice.prepare(["하나은행"]))
    assert not voice.hello_file(hello).exists()   # 다르게 읽은 소리는 쓰지 않는다
    monkeypatch.setattr(voice, "dial", lambda: dialed.append(1) or Live(hello))
    asyncio.run(voice.prepare(["하나은행"]))
    asyncio.run(voice.prepare(["하나은행"]))
    assert voice.hello_file(hello).read_bytes() == b"12" and len(dialed) == 2
