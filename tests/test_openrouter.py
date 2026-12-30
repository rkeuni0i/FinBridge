"""OpenRouter로 Gemini를 부르는 부분. 네트워크는 쓰지 않는다."""
import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rebuild" / "app"))
import agent  # noqa: E402
import doc_answer  # noqa: E402
import openrouter  # noqa: E402

KEY = "sk-test"


def serve(monkeypatch, lines, code=200):
    seen = []

    def reply(req):
        seen.append(req)
        return httpx.Response(code, text="\n\n".join(lines) + "\n\n")
    monkeypatch.setenv("OPENROUTER_API_KEY", KEY)
    monkeypatch.setattr(openrouter, "_client", httpx.Client(transport=httpx.MockTransport(reply)))
    monkeypatch.setattr(agent, "GEMINI_API_OVERRIDE", "openrouter")
    return seen


def say(text=None, **more):
    return "data: " + json.dumps({"choices": [{"delta": {"content": text}}], **more}, ensure_ascii=False)


USAGE = {"prompt_tokens": 10, "completion_tokens": 7, "cost": 0.0123, "completion_tokens_details": {"reasoning_tokens": 3}}


def test_streams_and_reports_real_cost(monkeypatch):
    seen, heard = serve(monkeypatch, [": OPENROUTER PROCESSING", say("안녕"), say("하세요"), say("", usage=USAGE), "data: [DONE]"]), []
    g = agent.gemini("지시", "말", 100, doc_answer.SCHEMA, on_text=heard.append)
    assert heard == ["안녕", "안녕하세요"] and g["text"] == "안녕하세요"
    assert (g["입력"], g["출력"], g["생각"], g["비용"], g["api"]) == (10, 7, 3, 0.0123, "openrouter")
    sent = json.loads(seen[0].content)
    assert sent["model"] == "google/gemini-3.8-flash"
    assert all(p.startswith("google-") for p in sent["provider"]["only"]) and sent["provider"]["data_collection"] == "deny"
    schema = sent["response_format"]["json_schema"]["schema"]
    assert list(schema["properties"]) == ["found", "say"] and schema["properties"]["say"]["items"]["properties"]["e"]["items"] == {"type": "integer"}


@pytest.mark.parametrize("lines, code", [
    (['{"error": {"message": "limit"}}'], 429),
    ([say("반쯤"), 'data: {"error": {"code": 502, "message": "bad"}}'], 200),
    ([say("반쯤")], 200),   # [DONE] 없이 끊김
])
def test_errors_are_raised_without_key(monkeypatch, lines, code):
    serve(monkeypatch, lines, code)
    with pytest.raises(openrouter.OpenRouterError) as e:
        agent.gemini("지시", "말", 100)
    assert KEY not in str(e.value)
