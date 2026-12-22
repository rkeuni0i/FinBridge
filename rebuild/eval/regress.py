"""상위 판단 퇴보 확인: 실제 상담 기반 102문장(50 + 20 + 32)을 지금 지식베이스로 다시 재서 이전 버전과 비교한다.

    .venv/Scripts/python.exe rebuild/eval/regress.py [--rerun]

- 모델은 Decision 2, Developer API로 부른다(Vertex는 동시에 부르면 429). 이 102문장은 12-18에 이미 같은 경로로 잰 것이다. 같은 입력에 같은 답을 내므로 한 번만 잰다.
- 원답: data/rebuild/eval/regress_kb<version>.json. 규칙을 만들 때 본 문장이 섞여 있어 성능 근거가 아니라 퇴보 확인용이다.
"""
import argparse
import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import agent  # noqa: E402,F401  사용자 환경 변수(프로젝트)를 읽는다
import decision_top4  # noqa: E402
import top4_kb  # noqa: E402

EVAL = Path(__file__).resolve().parents[2] / "data" / "rebuild" / "eval"
SETS = ("top4_hard_ctx", "top4_hard20", "top4_kb_dev")


def load() -> list[tuple[str, dict]]:
    return [(f"{s}:{c['번호']}", c) for s in SETS for c in csv.DictReader((EVAL / f"{s}.csv").open(encoding="utf-8-sig"))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rerun", action="store_true")
    a = ap.parse_args()
    v = top4_kb.load()["version"]
    file = EVAL / f"regress_kb{v}.json"
    raw = json.loads(file.read_text(encoding="utf-8")) if file.exists() and not a.rerun else {}
    cases = load()
    todo = [(k, c) for k, c in cases if k not in raw]
    with ThreadPoolExecutor(6) as ex:
        for (k, _), r in zip(todo, ex.map(lambda t: decision_top4.classify(t[1]["문장"], api="dev", waits=(1, 3, 8, 0)), todo)):
            raw[k] = {x: r[x] for x in ("답", "확신도", "확률")}
    file.write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    for s in SETS:
        g = [(k, c) for k, c in cases if k.startswith(s + ":")]
        print(f"v{v} {s}: {sum(raw[k]['답'] == c['정답'] for k, c in g)}/{len(g)}")
    for k, c in cases:
        if raw[k]["답"] != c["정답"]:
            print("  틀림", k, c["정답"], "→", raw[k]["답"], round(raw[k]["확신도"], 2))


if __name__ == "__main__":
    main()
