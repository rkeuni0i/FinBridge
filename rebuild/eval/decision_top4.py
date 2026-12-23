"""Gemini Decision 1·2로 고객 첫 발화를 일반·대출·사기·카드 중 하나로 고른다.

    .venv/Scripts/python.exe rebuild/eval/decision_top4.py                      # 예시 문장 1개
    .venv/Scripts/python.exe rebuild/eval/decision_top4.py --text "카드를 잃어버렸어요"
    .venv/Scripts/python.exe rebuild/eval/decision_top4.py --model gemini-decision-1   # 2가 429일 때
    .venv/Scripts/python.exe rebuild/eval/decision_top4.py --api dev                   # decision-2를 Developer API로
    .venv/Scripts/python.exe rebuild/eval/run_top4.py --models decision --cases <CSV>   # 여러 문장 채점

- gemini-decision-2: Vertex AI Preview(REST, gcloud 로그인·GOOGLE_CLOUD_PROJECT). 요청 형식은 rebuild/app/server.py와 같다.
- gemini-decision-1: Vertex에는 없다(404). Gemini Developer API(POST generativelanguage.googleapis.com/v1beta/decisions,
  x-goog-api-key: GEMINI_API_KEY)로 부른다. 출처: https://aistudio.google.com/docs/decisions-api
- 무료 등급(Developer API)은 보낸 데이터를 Google이 제품 개선에 쓴다. AI Hub 원문은 유료 등급에서만 보낸다.
- Decision은 선택지마다 확률을 돌려주고 글은 만들지 않는다. 시스템 지시문·예시 칸이 없어서
  아래 질문(instructions)과 선택지 설명(criteria)이 판단의 전부다.
- 질문·선택지 설명·판단 기준은 지식베이스 rebuild/kb/top4.yaml에서 읽는다(LLM 지시문과 같은 문장).
  Decision에는 지시문 칸이 없어서 판단 기준을 질문 끝과, 규칙이 가리키는 카테고리의 설명 끝에 붙인다.
"""

import argparse
import json
import os
import time
import sys
from functools import lru_cache
from pathlib import Path

import httpx

MODEL = "gemini-decision-2"
MODELS = ["gemini-decision-2", "gemini-decision-1"]   # 2가 계속 429면 --model gemini-decision-1
ENDPOINT = "https://aiplatform.googleapis.com/v1beta1/projects/{project}/locations/global/decisions"   # Vertex
DEV_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/decisions"                            # Developer API
VERTEX_MODELS = {"gemini-decision-2"}
WAITS = (5, 15, 30, 60, 120, 0)   # 평가용: 429·5xx 때 기다리는 시간(초). 상담 중에는 judge.py가 짧은 값을 준다
EXAMPLE = "적금 만기가 다음 주인데 그대로 다시 넣을 수 있나요?"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import top4_kb  # noqa: E402  지식베이스(rebuild/kb/top4.yaml): 질문·선택지 설명·판단 기준

_token = {"value": None, "until": 0.0}


@lru_cache(maxsize=1)
def http() -> httpx.Client:
    """연결을 이어 쓴다. 부를 때마다 새로 연결하면 그만큼 늦어진다."""
    return httpx.Client(timeout=30, limits=httpx.Limits(max_connections=32, keepalive_expiry=300))


def access_token() -> str:
    """ADC 토큰. 30분 동안 다시 쓴다."""
    if _token["value"] and time.time() < _token["until"]:
        return _token["value"]
    import google.auth
    from google.auth.transport.requests import Request
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(Request())
    _token.update(value=creds.token, until=time.time() + 30 * 60)
    return creds.token


def decide(text: str, project: str | None = None, model: str = MODEL, api: str | None = None, waits: tuple = WAITS) -> dict:
    """Decision API를 한 번 부른다. 429·5xx는 기다렸다가 다시 부른다.
    api: "vertex" | "dev". 없으면 decision-2는 vertex, decision-1은 dev(Vertex에 없음)."""
    body = {"model": model, "input": text, "questions": {"category": top4_kb.decision_question()}}
    return send(body, project, api, waits)


def send(body: dict, project: str | None = None, api: str | None = None, waits: tuple = WAITS) -> dict:
    """Decision API에 요청 하나를 보낸다. 429·5xx는 기다렸다가 다시 부른다."""
    api = api or ("vertex" if body["model"] in VERTEX_MODELS else "dev")
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    for wait in waits:
        if api == "vertex":
            url = ENDPOINT.format(project=project or os.environ["GOOGLE_CLOUD_PROJECT"])
            auth = {"Authorization": f"Bearer {access_token()}"}
        else:
            url, auth = DEV_ENDPOINT, {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}
        start = time.perf_counter()
        try:
            r = http().post(url, content=data, headers={**auth, "Content-Type": "application/json"})
        except httpx.HTTPError as e:
            raise RuntimeError(f"Decision API 연결 실패: {e!r}"[:300]) from None
        if r.status_code == 200:
            return {"request": body, "response": r.json(), "초": time.perf_counter() - start}
        if r.status_code not in (429, 500, 502, 503, 504) or not wait:
            raise RuntimeError(f"Decision API {r.status_code}: {r.text[:800]}")
        print(r.status_code, wait, "초 뒤 다시", flush=True)
        time.sleep(wait)


def classify(text: str, project: str | None = None, model: str = MODEL, api: str | None = None, waits: tuple = WAITS) -> dict:
    """run_top4.py와 같은 모양으로 돌려준다: 답(카테고리 이름), 초, 입력·출력 토큰 + 확률·확신도."""
    r = decide(text, project, model, api, waits)
    ans = r["response"].get("answers", {}).get("category", {})
    usage = r["response"].get("usage") or {}
    names = top4_kb.name_of()
    probs = {names.get(k, k): v for k, v in (ans.get("probabilities") or {}).items()}
    choice = ans.get("choice")
    return {"답": names.get(choice, choice or ""), "초": r["초"],
            "입력": usage.get("total_input_tokens") or usage.get("totalInputTokens"),
            "출력": usage.get("total_output_tokens") or usage.get("totalOutputTokens") or 0,
            "확신도": ans.get("confidence"), "확률": probs, "usage": usage}


def classify_many(items: dict[str, str], project: str | None = None, model: str = MODEL,
                  api: str | None = None, context: str | None = None, waits: tuple = WAITS) -> tuple[dict, dict]:
    """여러 발화를 다중 질문 한 번의 호출로 분류한다(top4_kb.decision_batch).
    돌려주는 것: (id → {답, 확신도, 확률}, 호출 정보 {초, 입력, 출력, 질문 수, usage})."""
    shared, questions = top4_kb.decision_batch(items, context=context)
    r = send({"model": model, "input": shared, "questions": questions}, project, api, waits)
    answers = r["response"].get("answers") or {}
    missing = [k for k in items if k not in answers]
    if missing:
        raise RuntimeError(f"Decision 응답에 답이 없는 질문: {missing[:5]} (prompt_feedback: {r['response'].get('prompt_feedback')})")
    names = top4_kb.name_of()
    out = {}
    for k in items:
        a = answers[k]
        out[k] = {"답": names.get(a.get("choice"), a.get("choice") or ""), "확신도": a.get("confidence"),
                  "확률": {names.get(o, o): v for o, v in (a.get("probabilities") or {}).items()}}
    usage = r["response"].get("usage") or {}
    return out, {"초": r["초"], "입력": usage.get("total_input_tokens"), "출력": usage.get("total_output_tokens") or 0,
                 "질문 수": len(items), "usage": usage}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", default=EXAMPLE)
    ap.add_argument("--raw", action="store_true", help="요청과 응답 원문도 출력한다")
    ap.add_argument("--model", default=MODEL, help="gemini-decision-2(기본) 또는 gemini-decision-1")
    ap.add_argument("--api", choices=["vertex", "dev"], help="부를 API. 없으면 decision-2는 vertex, decision-1은 dev")
    args = ap.parse_args()
    if args.raw:
        r = decide(args.text, model=args.model, api=args.api)
        print(json.dumps({"request": r["request"], "response": r["response"]}, ensure_ascii=False, indent=1))
    out = classify(args.text, model=args.model, api=args.api)
    print(f"모델: {args.model} ({args.api or ('vertex' if args.model in VERTEX_MODELS else 'dev')})")
    print(f"문장: {args.text}")
    print(f"답: {out['답']}  (확신도 {out['확신도']}, {out['초']:.2f}초)")
    for name, p in sorted(out["확률"].items(), key=lambda x: -x[1]):
        print(f"  {name}: {p:.3f}")
    print("usage:", json.dumps(out["usage"], ensure_ascii=False))


if __name__ == "__main__":
    main()
