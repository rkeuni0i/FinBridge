"""담당별 지식베이스. 담당마다 파일이 하나씩 있고(kb/fraud·loan·card·general.yaml) 자기 사실만 갖는다.

겹치는 사실은 한 파일에만 두고, 다른 담당은 `uses`에 항목 id를 적어 가져다 쓴다. 고칠 때는 원래 파일 한 곳만 고친다.
자기 항목이 하나도 없는 담당은 아직 '준비 중'이라 답하지 않고 상담원에게 연결한다.

    .venv/Scripts/python.exe rebuild/core/agent_kb.py     네 파일 검사
"""
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "rebuild"))
import fraud_kb  # noqa: E402

KB = ROOT / "rebuild" / "kb"
FILES = {"사기": "fraud", "대출": "loan", "카드": "card", "일반": "general"}


def load_all() -> dict[str, dict]:
    return {name: yaml.safe_load((KB / f"{f}.yaml").read_text(encoding="utf-8")) for name, f in FILES.items()}


def merge(name: str, kbs: dict[str, dict]) -> dict:
    """담당이 답할 때 쓰는 지식베이스: 자기 항목 + 가져온 항목(원래 담당은 from에 적힌다)."""
    own = {e["id"]: (n, e) for n, kb in kbs.items() for e in kb["entries"]}
    linked = [{**own[i][1], "from": own[i][0]} for i in kbs[name].get("uses") or []]
    return {**kbs[name], "entries": [*kbs[name]["entries"], *linked]}


def load(name: str) -> dict:
    return merge(name, load_all())


def ready(name: str) -> bool:
    return bool(load_all()[name]["entries"])


def check(kbs: dict[str, dict] | None = None) -> list[str]:
    kbs = kbs or load_all()
    errors, where = [], {}
    for n, kb in kbs.items():
        errors += [f"{n}: {e}" for e in fraud_kb.check(kb)]
        for e in kb["entries"]:
            if e["id"] in where:
                errors.append(f"항목 id가 두 파일에 있음: {e['id']} ({where[e['id']]}, {n})")
            where[e["id"]] = n
    for n, kb in kbs.items():
        for i in kb.get("uses") or []:
            if where.get(i) in (None, n):
                errors.append(f"{n}: 다른 담당에 없는 항목을 가져옴: {i}")
    quotes = Counter((f["source"], fraud_kb.flat(f["quote"])) for q in kbs.values() for f in {(x["source"], x["quote"]): x for e in q["entries"] for x in e["facts"]}.values())
    errors += [f"같은 원문 구절이 두 파일에 있음(uses로 가져다 쓸 것): [{s}] {q[:40]}" for (s, q), c in quotes.items() if c > 1]
    return errors


def summary() -> list[dict]:
    kbs = load_all()
    home = {e["id"]: (n, e["title"]) for n, kb in kbs.items() for e in kb["entries"]}
    return [{"담당": n, "파일": f"rebuild/kb/{FILES[n]}.yaml", "항목": len(kb["entries"]), "사실": sum(len(e["facts"]) for e in kb["entries"]),
             "가져다 씀": [{"id": i, "from": home[i][0], "title": home[i][1]} for i in kb.get("uses") or []], "준비됨": bool(kb["entries"])} for n, kb in kbs.items()]


if __name__ == "__main__":
    for s in summary():
        print(s["담당"], f"항목 {s['항목']} 사실 {s['사실']} 가져다 씀 {len(s['가져다 씀'])}", "준비됨" if s["준비됨"] else "준비 중(상담원 연결만)")
    bad = check()
    print("\n".join(bad) if bad else "검사 통과")
    raise SystemExit(bool(bad))
