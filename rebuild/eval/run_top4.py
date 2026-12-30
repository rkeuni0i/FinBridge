"""상위 분류(일반·대출·사기·카드)를 두 LLM으로 시험한다.

    .venv/Scripts/python.exe rebuild/eval/run_top4.py [--models gemini deepseek decision1 decision2] [--repeat 3] [--cases <CSV>]

- --cases를 주면 그 CSV(번호·문장·정답 열, 있으면 난이도·정답 근거·검토 필요)로 시험한다.
  원답은 data/rebuild/eval/<CSV 이름>_<모델><꼬리표>.json, 요약은 rebuild/reports/<CSV 이름>_eval<꼬리표>.json.
- Decision은 기본으로 문장 여러 개(--batch-size, 기본 50)를 다중 질문 한 번의 호출로 부른다(--decision-mode multi).
  공유 입력이 요청당 한 번만 계산돼 토큰이 준다. 원답은 <CSV 이름>_<모델>_multi<꼬리표>.json, 보고서 키는 '<모델> 다중질문'.
  --decision-mode single이면 예전처럼 한 문장에 한 번 부른다(파일 이름에 _multi 없음).
- 카테고리 설명·판단 기준은 지식베이스 rebuild/kb/top4.yaml(top4_kb.py)에서 읽는다.
  꼬리표는 지식베이스 version 1이면 없고(12-18 처음 비교), 2부터 _kb2처럼 붙는다. 기준이 다른 결과는 섞이지 않는다.

- 문장: rebuild/eval/top4_cases_20.csv (Claude가 지은 문장. 성능 근거가 아니라 동작 확인용)
- gemini-3.8-flash: models.yaml의 answer.api를 따른다. OpenRouter(OPENROUTER_API_KEY) 또는 Vertex AI(gcloud 로그인)
- deepseek/deepseek-v4.1-flash-1214: OPENROUTER_API_KEY (OpenRouter)
- 원답은 data/rebuild/eval/top4_<모델>.json에 저장해 이어서 할 수 있다. 요약은 rebuild/reports/top4_eval.json.
"""

import argparse
import csv
import json
import sys
import os
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "rebuild" / "eval" / "top4_cases_20.csv"
RAW = ROOT / "data" / "rebuild" / "eval"
REPORT = ROOT / "rebuild" / "reports" / "top4_eval.json"

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "rebuild" / "core"))
import openrouter  # noqa: E402  rebuild/core/openrouter.py
import top4_kb  # noqa: E402  지식베이스(rebuild/kb/top4.yaml)

LABELS = top4_kb.labels()
MODELS = {"gemini": "gemini-3.8-flash", "deepseek": "deepseek/deepseek-v4.1-flash-1214",
          # Gemini Decision: 지시문 없이 질문·선택지 설명(top4_kb.decision_question)만 보고 확률을 낸다. Developer API로 부른다.
          "decision1": "gemini-decision-1", "decision2": "gemini-decision-2"}
DEFAULT_MODELS = ["gemini", "deepseek"]

# 카테고리 설명과 판단 기준은 rebuild/kb/top4.yaml에 있다. 규칙이 없으면 12-18 처음 비교 때와 같은 문장이 된다.
SYSTEM = top4_kb.system_prompt()


def post(url: str, headers: dict, body: dict) -> dict:
    """429·5xx는 기다렸다가 다시 부른다."""
    data = json.dumps(body).encode()
    for wait in (5, 15, 30, 60, 120, 0):
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or not wait:
                raise RuntimeError(f"{e.code} {e.read().decode(errors='replace')[:500]}") from e
            print(e.code, wait, "초 뒤 다시", flush=True)
            time.sleep(wait)


_gemini = None


def ask_openrouter(text: str, waits) -> dict:
    for wait in waits:
        start = time.perf_counter()
        try:
            r = openrouter.complete(model=MODELS["gemini"], system=SYSTEM, contents=text, max_tokens=2000)
            return {"답": r["text"], "초": time.perf_counter() - start, **{k: r[k] for k in ("입력", "출력", "비용")}}
        except openrouter.OpenRouterError as e:
            if e.code not in (429, 500, 502, 503, 504, "끊김", "도중 오류") or not wait:
                raise
            print(e.code, wait, "초 뒤 다시", flush=True)
            time.sleep(wait)


def ask_gemini(text: str, waits=(5, 15, 30, 60, 120, 0)) -> dict:
    """models.yaml의 answer.api가 openrouter면 OpenRouter, 아니면 Vertex AI(gcloud 로그인, GOOGLE_CLOUD_PROJECT)."""
    if openrouter.api() == "openrouter":
        return ask_openrouter(text, waits)
    global _gemini
    from google import genai
    from google.genai import errors, types
    if _gemini is None:
        _gemini = genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location="global")
    config = types.GenerateContentConfig(system_instruction=SYSTEM, temperature=0, max_output_tokens=2000,
                                         thinking_config=types.ThinkingConfig(thinking_level="LOW"))
    for wait in waits:
        start = time.perf_counter()
        try:
            r = _gemini.models.generate_content(model=MODELS["gemini"], contents=text, config=config)
            break
        except errors.APIError as e:
            if e.code not in (429, 500, 503, 504) or not wait:
                raise
            print(e.code, wait, "초 뒤 다시", flush=True)
            time.sleep(wait)
    u = r.usage_metadata
    return {"답": (r.text or "").strip(), "초": time.perf_counter() - start, "입력": u.prompt_token_count,
            "출력": (u.candidates_token_count or 0) + (u.thoughts_token_count or 0)}


def ask_deepseek(text: str) -> dict:
    key = os.environ["OPENROUTER_API_KEY"]
    body = {"model": MODELS["deepseek"], "temperature": 0, "max_tokens": 2000,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]}
    start = time.perf_counter()
    r = post("https://openrouter.ai/api/v1/chat/completions", {"Authorization": f"Bearer {key}"}, body)
    sec = time.perf_counter() - start
    u = r.get("usage", {})
    return {"답": (r["choices"][0]["message"].get("content") or "").strip(), "초": sec,
            "입력": u.get("prompt_tokens"), "출력": u.get("completion_tokens"),
            "비용": u.get("cost"), "제공자": r.get("provider")}


def parse(answer: str) -> str | None:
    """답에 카테고리가 딱 하나 있을 때만 인정한다."""
    found = [l for l in LABELS if l in answer]
    return found[0] if len(found) == 1 else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", choices=list(MODELS), default=DEFAULT_MODELS)
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--cases", type=Path, default=CASES, help="번호·문장·정답 열이 있는 CSV")
    ap.add_argument("--decision-mode", choices=["multi", "single"], default="multi",
                    help="Decision: multi = 문장 여러 개를 다중 질문 한 번의 호출로(기본), single = 한 문장에 한 번")
    ap.add_argument("--batch-size", type=int, default=50, help="multi일 때 한 호출에 넣을 문장 수")
    args = ap.parse_args()
    cases = list(csv.DictReader(args.cases.open(encoding="utf-8-sig")))
    # 처음 20문장은 예전 파일 이름을 그대로 쓴다. 다른 문장 묶음은 파일 이름(stem)으로 나눈다.
    tag = "top4" if args.cases.resolve() == CASES.resolve() else args.cases.stem
    kb = top4_kb.suffix()   # 지식베이스 version 2부터 파일 이름에 _kb2 같은 꼬리표가 붙는다
    report_file = REPORT.with_name(f"{'top4' if tag == 'top4' else tag}_eval{kb}.json")
    RAW.mkdir(parents=True, exist_ok=True)
    report = json.loads(report_file.read_text(encoding="utf-8")) if report_file.exists() else {}

    for name in args.models:
        multi = name.startswith("decision") and args.decision_mode == "multi"
        if name.startswith("decision"):
            from decision_top4 import classify, classify_many
            ask = lambda s, m=MODELS[name]: classify(s, model=m, api="dev")  # noqa: E731
        else:
            llm = ask_gemini if name == "gemini" else ask_deepseek
            ask = lambda s, llm=llm: llm(f"[고객 발화]\n{s}")  # noqa: E731
        # 다중 질문 결과는 한 문장씩 부른 예전 결과와 섞이지 않게 파일·보고서 이름을 나눈다.
        file = RAW / f"{tag}_{name}{'_multi' if multi else ''}{kb}.json"
        key = MODELS[name] + (" 다중질문" if multi else "")
        raw = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
        for run in range(1, args.repeat + 1):
            todo = [c for c in cases if f"{c['번호']}|{run}" not in raw]
            if multi:
                for i in range(0, len(todo), args.batch_size):
                    chunk = todo[i:i + args.batch_size]
                    res, call = classify_many({f"c{c['번호']}": c["문장"] for c in chunk}, model=MODELS[name], api="dev")
                    for c in chunk:
                        # 입력 토큰은 호출 전체 값을 문장 수로 나눠 적는다(문장당). 호출 전체 값은 '호출 입력 토큰'.
                        raw[f"{c['번호']}|{run}"] = {**res[f"c{c['번호']}"], "초": call["초"],
                                                    "입력": (call["입력"] or 0) / len(chunk), "출력": call["출력"],
                                                    "호출": f"{run}-{i // args.batch_size + 1}",
                                                    "호출 입력 토큰": call["입력"], "질문 수": len(chunk)}
                    file.write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
                continue
            for c in todo:
                raw[f"{c['번호']}|{run}"] = ask(c["문장"])
                file.write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")

        rows, per_run = [], Counter()
        for c in cases:
            preds = [parse(raw[f"{c['번호']}|{run}"]["답"]) for run in range(1, args.repeat + 1)]
            for run, p in enumerate(preds, 1):
                per_run[run] += p == c["정답"]
            rows.append({"번호": c["번호"], "정답": c["정답"], "예측": preds,
                         "맞음": sum(p == c["정답"] for p in preds), "일관": len(set(preds)) == 1,
                         **{k: c[k] for k in ("난이도", "정답 근거", "검토 필요") if c.get(k)}})
        calls = [raw[f"{c['번호']}|{run}"] for c in cases for run in range(1, args.repeat + 1)]
        # API 호출 단위: 다중 질문은 여러 문장이 호출 하나를 나눠 쓴다.
        requests = {x.get("호출", i): (x["초"], x.get("호출 입력 토큰", x["입력"]) or 0) for i, x in enumerate(calls)}
        secs = sorted(t for t, _ in requests.values())
        total_in = sum(tok for _, tok in requests.values())
        n = len(cases)

        def acc(group: list[dict]) -> float | None:
            return sum(r["맞음"] for r in group) / (args.repeat * len(group)) if group else None

        def acc_by(col: str) -> dict:
            return {v: acc([r for r in rows if r.get(col) == v]) for v in dict.fromkeys(r.get(col) for r in rows) if v}

        confusion = Counter((r["정답"], p or "형식오류") for r in rows for p in r["예측"])
        report[key] = {
            "회차별 정답 수": {str(k): v for k, v in sorted(per_run.items())}, "문장 수": n, "반복": args.repeat,
            "정확도": acc(rows), "카테고리별 정확도": {l: acc([r for r in rows if r["정답"] == l]) for l in LABELS},
            "난이도별 정확도": acc_by("난이도") or None, "정답 근거별 정확도": acc_by("정답 근거") or None,
            "검토 필요 뺀 정확도": acc([r for r in rows if not r.get("검토 필요")]) if any(r.get("검토 필요") for r in rows) else None,
            "반복 간 답이 같은 문장": sum(r["일관"] for r in rows),
            "형식 오류": sum(p is None for r in rows for p in r["예측"]),
            "API 호출 수": len(requests), "총 입력 토큰": total_in,
            "응답 시간 중앙값(초, 호출당)": secs[len(secs) // 2], "응답 시간 최대(초, 호출당)": secs[-1],
            "평균 입력 토큰(문장당)": sum(x["입력"] or 0 for x in calls) / len(calls),
            "평균 출력 토큰": sum(x["출력"] or 0 for x in calls) / len(calls),
            "총비용(USD, OpenRouter 보고)": sum(x.get("비용") or 0 for x in calls) if name == "deepseek" else None,
            # Decision 1·2 유료 등급 입력 단가 $0.10 / 1M 토큰(출력 토큰 없음). 무료 등급이면 0.
            "추정 비용(USD, Decision 유료 단가)": total_in * 0.10 / 1e6 if name.startswith("decision") else None,
            "평균 확신도(Decision)": sum(x["확신도"] for x in calls) / len(calls) if "확신도" in calls[0] else None,
            "틀린 답의 평균 확신도(Decision)": (lambda w: sum(w) / len(w) if w else None)(
                [raw[f"{c['번호']}|{run}"]["확신도"] for c in cases for run in range(1, args.repeat + 1)
                 if parse(raw[f"{c['번호']}|{run}"]["답"]) != c["정답"]]) if "확신도" in calls[0] else None,
            "혼동(정답→예측)": {f"{a}→{b}": v for (a, b), v in sorted(confusion.items()) if a != b},
            "틀린 문장": [r for r in rows if r["맞음"] < args.repeat],
        }
        print(key, json.dumps({k: v for k, v in report[key].items() if k != "틀린 문장"}, ensure_ascii=False, indent=1))
    report_file.parent.mkdir(parents=True, exist_ok=True)
    report_file.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
