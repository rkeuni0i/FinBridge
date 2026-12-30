"""OpenRouter로 Gemini 3.8 Flash를 부른다(사용자 결정 12-29). 키는 환경 변수 OPENROUTER_API_KEY.

- 어느 경로로 부를지는 rebuild/kb/models.yaml의 answer.api가 정한다. 여기서는 api()로 읽는다.
- 모델을 실제로 돌리는 곳은 구글(Vertex, AI Studio)로만 묶는다. 입력을 모으는 곳(data_collection)은 쓰지 않는다.
- 비용은 OpenRouter가 응답에 적어 준 실제 금액을 쓴다.
"""
import json
import os
import threading
from pathlib import Path
from types import SimpleNamespace

import httpx
import yaml

ROOT = Path(__file__).resolve().parents[2]
URL = "https://openrouter.ai/api/v1"
GOOGLE = ["google-vertex/global", "google-ai-studio"]   # 앞이 먼저, 실패하면 다음
PROVIDER = {"order": GOOGLE, "only": GOOGLE, "data_collection": "deny"}
_client, _lock = None, threading.Lock()


class OpenRouterError(RuntimeError):
    def __init__(self, code, message: str):
        super().__init__(f"OpenRouter {code}: {message[:300]}")
        self.code = code


def api() -> str:
    return yaml.safe_load((ROOT / "rebuild/kb/models.yaml").read_text(encoding="utf-8"))["answer"].get("api", "vertex")


def client() -> httpx.Client:
    """연결을 다시 쓰려고 하나만 만든다."""
    global _client
    with _lock:
        if _client is None:
            _client = httpx.Client(timeout=httpx.Timeout(60, connect=10))
        return _client


def headers() -> dict:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise OpenRouterError("키 없음", "환경 변수 OPENROUTER_API_KEY가 없습니다")
    return {"Authorization": f"Bearer {key}"}


def warm_up() -> None:
    client().get(f"{URL}/key", headers=headers()).raise_for_status()


def json_schema(s: dict) -> dict:
    """Gemini 형식(대문자 type, property_ordering)을 표준 JSON Schema로 바꾼다."""
    out = {"type": s["type"].lower()}
    if "properties" in s:
        names = s.get("property_ordering") or list(s["properties"])
        out.update(properties={k: json_schema(s["properties"][k]) for k in names}, required=s.get("required", names), additionalProperties=False)
    if "items" in s:
        out["items"] = json_schema(s["items"])
    return out


def body(model: str, system: str, contents: str, max_tokens: int, schema: dict | None = None, level: str = "LOW", as_json: bool = False) -> dict:
    b = {"model": f"google/{model}", "stream": True, "temperature": 0, "max_tokens": max_tokens, "reasoning": {"effort": level.lower()},
         "provider": PROVIDER, "messages": [{"role": "system", "content": system}, {"role": "user", "content": contents}]}
    if schema:
        b["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": json_schema(schema)}}
    elif as_json:
        b["response_format"] = {"type": "json_object"}
    return b


def stream(**kw):
    """만들어지는 대로 .text를 낸다. 마지막 조각에 .usage(토큰, 비용)가 붙는다."""
    done = False
    with client().stream("POST", f"{URL}/chat/completions", headers=headers(), json=body(**kw)) as r:
        if r.status_code != 200:
            raise OpenRouterError(r.status_code, r.read().decode(errors="replace"))
        for line in r.iter_lines():
            if not line.startswith("data:"):   # ': OPENROUTER PROCESSING' 같은 신호
                continue
            if line[5:].strip() == "[DONE]":
                done = True
                break
            d = json.loads(line[5:])
            if d.get("error"):   # 답을 만드는 도중의 오류는 200 뒤에 온다
                raise OpenRouterError(d["error"].get("code"), str(d["error"].get("message")))
            c = (d.get("choices") or [{}])[0]
            if c.get("finish_reason") == "error":
                raise OpenRouterError("도중 오류", str(c.get("error") or ""))
            yield SimpleNamespace(text=(c.get("delta") or {}).get("content") or "", usage=d.get("usage"))
    if not done:
        raise OpenRouterError("끊김", "답이 끝나기 전에 연결이 끊겼습니다")


def usage(u: dict | None) -> dict:
    u = u or {}
    return {"입력": u.get("prompt_tokens"), "출력": u.get("completion_tokens"), "생각": (u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0,
            "비용": u.get("cost")}


def complete(**kw) -> dict:
    """다 만든 답 한 번. {text, 입력, 출력, 생각, 비용}"""
    text, u = "", None
    for r in stream(**kw):
        text, u = text + r.text, r.usage or u
    return {"text": text.strip(), **usage(u)}
