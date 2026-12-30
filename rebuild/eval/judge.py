"""판단 에이전트의 분류: Decision 2가 먼저, 실패하면 Gemini 3.8 Flash가 대신한다.

    .venv/Scripts/python.exe rebuild/eval/judge.py --text "카드를 잃어버렸어요"
    .venv/Scripts/python.exe rebuild/eval/judge.py --text "카드를 잃어버렸어요" --fail   # 대체 경로 확인(Decision을 부르지 않는다)

- 모델은 rebuild/kb/models.yaml, 판단 기준은 rebuild/kb/top4.yaml에서 읽는다.
- 상담 중에는 오래 기다릴 수 없어서 Decision은 1초 뒤 한 번만 다시 부르고 바로 대체한다.
  (평가용 run_top4.py는 예전처럼 끝까지 기다린다.)
- 대체 모델을 부르는 경로는 models.yaml의 answer.api를 따른다(OpenRouter).
- 대체 분류에는 확률이 없다. 확신도 None은 '확신할 수 없음'으로 다뤄야 한다.
"""

import argparse
import json
import sys
from functools import lru_cache
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decision_top4  # noqa: E402
import run_top4  # noqa: E402

LIVE_WAITS = (1, 0)


@lru_cache
def models() -> dict:
    return yaml.safe_load((Path(__file__).resolve().parents[1] / "kb" / "models.yaml").read_text(encoding="utf-8"))


def _fallback(text: str) -> dict:
    name = models()["judge_fallback"]["model"]
    assert run_top4.MODELS["gemini"] == name, "run_top4의 gemini와 judge_fallback 모델이 다르다"
    r = run_top4.ask_gemini(f"[고객 발화]\n{text}", waits=LIVE_WAITS)
    label = run_top4.parse(r["답"])
    if label is None:
        raise RuntimeError(f"대체 모델이 카테고리로 답하지 않았다: {r['답'][:80]}")
    return {**r, "답": label, "확신도": None, "확률": {}, "모델": name}


def judge(text: str, _fail: bool = False) -> dict:
    """고객 말 하나를 분류한다. 돌려주는 것: {답, 확신도, 확률, 모델, 초, …}. 대체했으면 '대체 이유'가 있다."""
    m = models()["judge"]
    try:
        if _fail:
            raise RuntimeError("시험용 실패")
        r = decision_top4.classify(text, model=m["model"], api=m["api"], waits=LIVE_WAITS)
        if not r["답"]:
            raise RuntimeError("Decision 응답에 답이 없다")
        return {**r, "모델": m["model"]}
    except (RuntimeError, OSError) as e:   # HTTP 오류(send), 연결 오류·시간 초과(URLError, TimeoutError)
        return {**_fallback(text), "대체 이유": str(e)[:200]}


def judge_many(items: dict[str, str], context: str) -> tuple[dict, dict]:
    """한 고객의 질문 여러 개를 한 번에 분류한다. Decision이 실패하면 질문마다 대체 모델을 부른다(맥락 없이)."""
    m = models()["judge"]
    try:
        return decision_top4.classify_many(items, model=m["model"], api=m["api"], context=context, waits=LIVE_WAITS)
    except (RuntimeError, OSError) as e:
        out = {k: _fallback(v) for k, v in items.items()}
        return out, {"초": sum(r["초"] for r in out.values()), "입력": sum(r["입력"] or 0 for r in out.values()),
                     "대체 이유": str(e)[:200]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=True)
    ap.add_argument("--fail", action="store_true")
    a = ap.parse_args()
    print(json.dumps({k: v for k, v in judge(a.text, a.fail).items() if k != "usage"}, ensure_ascii=False, indent=1))
