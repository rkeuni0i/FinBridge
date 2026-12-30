"""채팅에 나가는 말은 '손님'이 아니라 '고객'이라고 한다. 근거 원문은 그대로 둔다. 실제 모델은 부르지 않는다."""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "rebuild" / "core"), str(ROOT / "rebuild" / "app"), str(ROOT / "rebuild")]
import agent  # noqa: E402
import assist  # noqa: E402
import doc_answer  # noqa: E402

SAY = "직장인론은 손님의 신용도에 따라 대출이 제한될 수 있습니다."
WANT = "직장인론은 고객의 신용도에 따라 대출이 제한될 수 있습니다."
CHUNK = {"id": "x.1", "title": "직장인론", "text": SAY}


def fake(monkeypatch, body):
    text = json.dumps(body, ensure_ascii=False)

    def gemini(system, contents, *a, on_text=None, **k):
        if on_text:
            on_text(text)
        return {"text": text, "모델": "gemini-3.8-flash", "초": 0.0, "첫 글": 0.0, "입력": 1, "출력": 1, "생각": 0, "api": "시험", "비용": 0.0}
    monkeypatch.setattr(agent, "gemini", gemini)


def test_document_answer(monkeypatch):
    fake(monkeypatch, {"found": True, "say": [{"s": SAY, "e": [1]}]})
    heard = []
    r = doc_answer.ask("대출", "hana", "대출이 왜 안 되나요?", [CHUNK], on_say=heard.append)
    assert heard == [WANT] and r["답"] == WANT
    assert r["근거"][0]["text"] == SAY


def test_staff_draft(monkeypatch):
    fake(monkeypatch, {"replies": [{"say": [{"s": SAY, "e": [1]}]}]})
    assert assist.drafts("하나은행", [CHUNK], "대출이 왜 안 되나요?", "")["추천"][0]["글"] == WANT


def test_fraud_answer(monkeypatch):
    fake(monkeypatch, {"answer": "손님, 바로 신고해 주세요.", "facts": []})
    assert agent.answer("사기", "사기당했어요", [])["답"] == "고객님, 바로 신고해 주세요."


def test_fixed_sentences():
    """정해진 문장에도 '손님'이 없다. q는 은행 문서에서 옮긴 근거 구절이라 뺀다."""
    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k != "q":
                    yield from walk(v)
        elif isinstance(x, list):
            for v in x:
                yield from walk(v)
        elif isinstance(x, str):
            yield x
    for f in (ROOT / "rebuild" / "kb").glob("*.yaml"):
        assert not [s for s in walk(yaml.safe_load(f.read_text(encoding="utf-8"))) if "손님" in s], f.name
