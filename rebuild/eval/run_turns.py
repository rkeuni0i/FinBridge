"""이어지는 말 시험을 상위 판단 모듈(core/turn.py)로 잰다. 102문장의 첫말 판단도 같은 모듈로 다시 잰다.

    .venv/Scripts/python.exe rebuild/eval/run_turns.py turns_dev [first102] [turns_holdout]
"""
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "rebuild" / x) for x in ("app", "core", "eval")]
import agent  # noqa: E402,F401  사용자 환경 변수
import regress  # noqa: E402
import turn  # noqa: E402

EVAL = ROOT / "data" / "rebuild" / "eval"


def load(name: str) -> list[dict]:
    if name == "first102":
        return [{"번호": k, "종류": "첫말", "담당": None, "정답": c["정답"], "앞 대화": [], "말": c["문장"]} for k, c in regress.load()]
    return json.loads((EVAL / f"{name}.json").read_text(encoding="utf-8"))


def one(c: dict) -> dict:
    st = turn.State(current=c["담당"], history=list(c["앞 대화"]), visiting=c.get("잠깐 담당"))
    j = turn.judge(st, c["말"], waits=(1, 3, 8, 0))
    return {**turn.decide(st, j), "초": j["초"], "입력": j["입력"], "대체": j.get("대체 이유"), "answers": j["answers"]}


def right(c: dict, r: dict) -> bool:
    """정답 '방식'이 있으면(잠깐 | 넘김) 담당뿐 아니라 넘기는 방식도 맞아야 한다."""
    return r["category"] == c["정답"] and (not c.get("방식") or (c["방식"] == "잠깐") == bool(r.get("visit")))


def main() -> None:
    for name in sys.argv[1:] or ["turns_dev"]:
        cases = load(name)
        with ThreadPoolExecutor(8) as ex:
            res = list(ex.map(one, cases))
        (EVAL / f"{name}_result.json").write_text(json.dumps([{**{k: c[k] for k in ("번호", "종류", "담당", "정답")}, **r} for c, r in zip(cases, res)],
                                                             ensure_ascii=False, indent=1), encoding="utf-8")
        ok, n = Counter(), Counter()
        for c, r in zip(cases, res):
            n[c["종류"]] += 1
            ok[c["종류"]] += right(c, r)
        sec = sorted(r["초"] for r in res)
        print(name, {k: f"{ok[k]}/{n[k]}" for k in n}, "| 되묻기", sum(r["action"] == "되묻기" for r in res), "상담원", sum(r["action"] == "상담원" for r in res),
              "대체", sum(bool(r["대체"]) for r in res), "| 중앙값 %.2f초" % sec[len(sec) // 2], "| 긴급도", dict(Counter(r["urgency"] for r in res)))
        for c, r in zip(cases, res):
            if not right(c, r):
                print("  ", c["번호"], c["종류"], f"담당 {c['담당']} 정답 {c['정답']} → {r['category']}", r["reason"],
                      {k: round(v, 2) for k, v in r.get("신호", {}).items()}, "|", c["말"][:80])


if __name__ == "__main__":
    main()
